"""思维导图：把视频内容整理成层级结构。

为什么按需生成而不是塞进总结
--------------------------
总结的提示词已经要产出结论、正文、标签与章节，输出长度接近 `MAX_OUTPUT_TOKENS`。
再往里加一棵树，最直接的后果是整份 JSON 有概率被截断——那时用户会连摘要一起丢掉。
因此导图做成独立的一次调用：只有在用户真的点开「思维导图」时才会发生，
结果落盘缓存，同一任务不重复花钱。

**结构由模型给，深度与宽度由本地夹。** 模型的层级经常无限套娃或一层塞十几项，
所以这里对深度、每层子节点数、标题字数都做了硬限制，超出的直接裁掉，
而不是把一坨没法阅读的树丢给前端。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from .config import settings
from .llm_client import LLMCancelled, LLMError, chat
from .models import MindmapNode, MindmapResult
from .subtitle_parser import Segment
from .summarizer import _extract_json_object, _strip_code_fence

logger = logging.getLogger(__name__)

MAX_OUTPUT_TOKENS = 3072

# 结构上限。导图的价值在于「一眼看清骨架」，节点过多就退化成目录了。
MAX_DEPTH = 3
MAX_CHILDREN = 8
MAX_TITLE_CHARS = 28
MAX_DETAIL_CHARS = 60
MAX_TOTAL_NODES = 80

SYSTEM_PROMPT = (
    "你是一个擅长知识结构化的视频内容分析师。用户会给你一段带编号的字幕片段，"
    "请把它整理成一棵用于「思维导图」的层级结构。\n\n"
    "必须遵守的规则：\n"
    "1. 只依据字幕内容整理，不要引入字幕里没有的信息。\n"
    "2. 第 1 层是视频主题，第 2 层是 3 到 6 个主要板块，第 3 层是每个板块下的"
    "关键论据、例子或结论。最多三层，不要再往下展开。\n"
    "3. 每个节点写 title（不超过 20 字，名词性短语，不要整句）与 detail"
    "（不超过 40 字，补充说明，可为空字符串）。\n"
    "4. 同层节点不要重复，不要出现「其他」「总结」这类没有信息量的节点。\n"
    "5. 全部使用简体中文。编号只是内部标记，不要出现在任何节点文字里。\n\n"
    "只输出一个 JSON 对象，不要任何解释文字，不要用代码围栏包裹。字段如下：\n"
    "{\n"
    '  "root": {\n'
    '    "title": "视频主题，20 字以内",\n'
    '    "detail": "一句话概括这个视频讲了什么",\n'
    '    "children": [\n'
    '      {"title": "板块名", "detail": "一句话说明", "children": [\n'
    '        {"title": "要点", "detail": "补充说明", "children": []}\n'
    "      ]}\n"
    "    ]\n"
    "  }\n"
    "}"
)


class MindmapError(Exception):
    """导图生成失败，message 可直接展示给用户。"""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass
class MindmapInput:
    """一次导图生成的输入。"""

    segments: list[Segment]
    title: str = "未命名视频"
    duration: Optional[int] = None
    uploader: Optional[str] = None


def build_messages(data: MindmapInput) -> list[dict[str, str]]:
    """构造请求消息。同总结：只给「编号 + 文本」，不给时间，避免模型复述时间戳。"""
    body = "\n".join(f"[{segment.index}] {segment.text}" for segment in data.segments)
    duration_text = f"视频总时长约 {data.duration} 秒。" if data.duration else ""
    uploader_text = f"作者：{data.uploader}。" if data.uploader else ""

    user = (
        f"视频标题：{data.title}。{duration_text}{uploader_text}\n\n"
        "以下是字幕片段：\n\n"
        f"{body}\n\n"
        "请按前述要求输出用于思维导图的 JSON。"
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def _clean_text(value: Any, limit: int) -> str:
    """把节点文字归一成受长度限制的纯字符串。"""
    if isinstance(value, str):
        text = value.strip()
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        text = str(value)
    else:
        text = ""

    text = text.replace("\n", " ").strip()
    if len(text) > limit:
        text = text[:limit].rstrip() + "…"
    return text


def _to_node(payload: Any, depth: int, counter: list[int]) -> Optional[MindmapNode]:
    """把模型给出的一个节点转成受结构限制的 MindmapNode。

    递归入口统一在这里做裁剪：标题为空、超出总节点预算、层级过深都返回 None，
    由调用方跳过，而不是抛异常让整张图失败。
    """
    if not isinstance(payload, dict) or counter[0] >= MAX_TOTAL_NODES:
        return None

    title = _clean_text(payload.get("title") or payload.get("name"), MAX_TITLE_CHARS)
    if not title:
        return None

    counter[0] += 1
    node = MindmapNode(
        title=title,
        detail=_clean_text(payload.get("detail") or payload.get("description"), MAX_DETAIL_CHARS),
    )

    if depth >= MAX_DEPTH:
        return node

    raw_children = payload.get("children")
    if isinstance(raw_children, list):
        for item in raw_children[:MAX_CHILDREN]:
            child = _to_node(item, depth + 1, counter)
            if child is not None:
                node.children.append(child)
    return node


def parse_mindmap_output(text: str) -> MindmapNode:
    """解析模型输出为导图根节点。

    复用总结模块的三层兜底（直接解析 → 剥代码围栏 → 提取最外层花括号），
    这两个助手函数的实现细节见 `summarizer.py` 的注释。
    """
    candidate = _strip_code_fence(text)
    parsed: Any = None
    for attempt in (candidate, _extract_json_object(candidate)):
        if not attempt:
            continue
        try:
            parsed = json.loads(attempt)
            break
        except (ValueError, TypeError):
            continue

    if not isinstance(parsed, dict):
        raise MindmapError("模型返回的不是合法结构，请重试")

    # 模型有时会把整棵树包一层 root 之外的键，两种都接受
    root_payload = parsed.get("root") if isinstance(parsed.get("root"), dict) else parsed
    root = _to_node(root_payload, 1, [0])
    if root is None or not root.children:
        raise MindmapError("未能从模型输出中整理出可用的导图结构，请重试")
    return root


def run_mindmap(
    data: MindmapInput,
    *,
    should_cancel: Optional[Callable[[], bool]] = None,
) -> MindmapResult:
    """生成一棵导图。抛出 MindmapError 表示失败，message 可直接展示。"""
    if not data.segments:
        raise MindmapError("这个视频还没有可用于生成导图的字幕内容")

    try:
        reply = chat(
            build_messages(data),
            temperature=0.3,
            max_tokens=MAX_OUTPUT_TOKENS,
            should_cancel=should_cancel,
        )
    except LLMCancelled:
        raise
    except LLMError as exc:
        raise MindmapError(exc.message) from exc

    root = parse_mindmap_output(reply.text)

    return MindmapResult(
        root=root,
        model=settings.llm_model,
        generated_at=datetime.now(timezone.utc).astimezone(),
    )
