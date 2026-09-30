"""AI 问答：基于已取回的字幕做多轮追问。

设计要点
--------
**不引入向量库。** 问答的上下文就是总结阶段已经取回并落盘的那份字幕语义段，
体积在 `SUMMARY_MAX_CHARS` 以内，一次性放进上下文即可。为几千字字幕建索引、
维护向量库与数据库，成本远高于收益，也与「尽量轻量、不引数据库」的既定定位冲突。
真正需要检索的是数小时长视频，那时才值得把检索单独做一层。

**时间戳必须由本地校验。** 问答与总结不同：总结只让模型挑边界、时间由程序算，
而问答要让模型在句子中间引用具体时间点。因此这里把**带真实时间戳**的字幕交给模型，
并在返回后再做一次过滤——落在视频时长之外的引用会被去掉，落在区间内的会被吸附到
最近的语义段起点。这样前端渲染出的每一个时间点都一定跳得动。

**字幕是可信数据，提问是不可信数据。** 系统提示里写死「只依据字幕作答」，
用户消息只承载提问本身，历史只允许 user / assistant 两种角色（见 `models.QARequest`），
避免使用者用一条伪造的 system 消息把约束顶掉。
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Callable, Optional

from .llm_client import LLMCancelled, LLMError, chat
from .models import QAMessage
from .subtitle_parser import Segment, format_timestamp

logger = logging.getLogger(__name__)

# 问答的输出上限。回答是对话式内容，不需要总结那么长的预算。
MAX_OUTPUT_TOKENS = 2048

# 随请求回传的历史轮数（一轮 = 提问 + 回复）。再多对回答质量几乎没有帮助，
# 反而会挤占字幕本身的上下文预算。
HISTORY_TURNS = 6

# 引用时间点的写法：半角或全角方括号，允许 mm:ss 与 hh:mm:ss 两种粒度。
_CITATION_RE = re.compile(r"[\[【]\s*(\d{1,3}):(\d{1,2})(?::(\d{1,2}))?\s*[\]】]")

SYSTEM_PROMPT = (
    "你是一个视频内容助手。用户会先给你一段带真实时间戳的视频字幕，"
    "然后围绕这个视频提问。\n\n"
    "必须遵守的规则：\n"
    "1. 只依据给定字幕作答。字幕里没有提到的内容，直接说「字幕里没有提到」，"
    "不要用你的背景知识补全，也不要臆测。\n"
    "2. 当你引用了视频里的具体位置时，在句子里写上时间点，格式为 [mm:ss]，"
    "例如「作者在 [03:12] 提到……」。时间点必须来自给定字幕，不要自己编造。\n"
    "3. 回答要直接、具体，贴合用户问的角度；不要复述整段字幕，也不要把整份摘要重抄一遍。\n"
    "4. 全部使用简体中文，可以用简短的列表组织要点。\n"
    "5. 不要提及「字幕片段」「编号」「上下文」这类系统措辞，直接回答内容本身。"
)


class QAError(Exception):
    """问答失败，message 可直接展示给用户。"""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass
class QAInput:
    """一次提问的输入。"""

    segments: list[Segment]
    question: str
    history: list[QAMessage]
    title: str = "未命名视频"
    duration: Optional[int] = None
    uploader: Optional[str] = None


def build_qa_messages(data: QAInput) -> list[dict[str, str]]:
    """构造请求消息。

    结构是「系统规则 → 字幕（作为第一轮上下文）→ 简短确认 → 历史对话 → 当前提问」。
    把字幕放在一次独立的消息里而不是塞进系统提示，是为了让模型明确区分
    「材料」与「规则」，实测更不容易把规则当内容复述出来。
    """
    transcript = "\n".join(
        f"[{format_timestamp(segment.start)}] {segment.text}" for segment in data.segments
    )

    duration_text = f"视频总时长约 {format_timestamp(data.duration)}。" if data.duration else ""
    uploader_text = f"作者：{data.uploader}。" if data.uploader else ""

    messages: list[dict[str, str]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"视频标题：{data.title}。{duration_text}{uploader_text}\n\n"
                "以下是这个视频的字幕，每行开头方括号里是时间点：\n\n"
                f"{transcript}"
            ),
        },
        {"role": "assistant", "content": "已读取字幕，请提问。"},
    ]

    history = data.history[-HISTORY_TURNS * 2 :]
    for message in history:
        messages.append({"role": message.role, "content": message.content})

    messages.append({"role": "user", "content": data.question})
    return messages


def _citation_seconds(match: re.Match[str]) -> Optional[int]:
    """把一条引用还原成秒数。三个捕获组分别是第一段、第二段、可选第三段。"""
    first, second, third = match.group(1), match.group(2), match.group(3)
    try:
        if third is None:
            # mm:ss
            return int(first) * 60 + int(second)
        # hh:mm:ss
        return int(first) * 3600 + int(second) * 60 + int(third)
    except (TypeError, ValueError):
        return None


def _snap_to_segment(seconds: float, segments: list[Segment]) -> float:
    """把秒数吸附到最近的语义段起点。

    模型引用某句话时给的时间往往落在段中间，而界面上可跳转的锚点是段落起点。
    吸附之后，点开引用一定落在说到那句话的位置附近，而不是飘在两句之间。
    """
    for segment in segments:
        if segment.start <= seconds <= segment.end:
            return segment.start

    # 不在任何段内：取起点最接近的一段
    nearest = min(segments, key=lambda item: abs(item.start - seconds))
    return nearest.start


def normalize_citations(text: str, segments: list[Segment]) -> str:
    """校验并规整回答里的时间引用。

    - 落在视频时长之外的引用直接删掉（模型编造的时间点不该被渲染成可点击链接）
    - 落在时长之内的引用吸附到最近的语义段起点，并统一成 mm:ss / hh:mm:ss
    """
    if not text or not segments:
        return text

    last_end = segments[-1].end + 1.0

    def replace(match: re.Match[str]) -> str:
        seconds = _citation_seconds(match)
        if seconds is None:
            return ""
        if seconds < 0 or seconds > last_end:
            logger.debug("丢弃越界的时间引用：%s", match.group(0))
            return ""
        return f"[{format_timestamp(_snap_to_segment(seconds, segments))}]"

    return _CITATION_RE.sub(replace, text)


def run_qa(
    data: QAInput,
    *,
    on_delta: Optional[Callable[[str], None]] = None,
    should_cancel: Optional[Callable[[], bool]] = None,
) -> str:
    """执行一次问答，返回已规整时间引用的回答文本。

    抛出 QAError 表示失败，message 可直接展示给用户；
    抛出 LLMCancelled 表示用户主动中止，上层按「已停止」处理而不是报错。
    """
    if not data.segments:
        raise QAError("这个视频还没有可用于提问的字幕内容")

    messages = build_qa_messages(data)
    try:
        reply = chat(
            messages,
            # 问答要的是「照着字幕说清楚」，不是创作，温度压低更贴合事实
            temperature=0.2,
            max_tokens=MAX_OUTPUT_TOKENS,
            should_cancel=should_cancel,
            on_delta=on_delta,
        )
    except LLMCancelled:
        raise
    except LLMError as exc:
        raise QAError(exc.message) from exc

    answer = reply.text.strip()
    if not answer:
        raise QAError("模型没有返回内容，请重新提问")

    # 流式下发的增量是未规整的原文，最终回答以这里返回的规整结果为准，
    # 前端收到完成帧后用它覆盖屏幕上那段文本。
    return normalize_citations(answer, data.segments)
