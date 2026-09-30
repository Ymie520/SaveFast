"""AI 视频总结：提示词、模型输出解析、时间戳回填与 Markdown 渲染。

设计要点
--------
**时间戳由本地计算，模型只挑边界。**
模型拿到的字幕是「编号 + 文本」，看不到任何时间。它只需要回答「第几段开始新一章」，
真实秒数由本模块用字幕时间表回填。这样模型即使返回了不存在的编号，也只会被夹到
合法范围内，永远不会产生视频里不存在的时间点。

**一次调用产出全部字段。**
`qwen3.8-flash` 支持很长的输出，一次拿回 JSON 比「分两次调用再拼接」更快也更省。
代价是 JSON 若被截断会全盘失效，因此 `parse_model_output()` 做了三层兜底：
剥掉代码围栏 → 提取最外层花括号 → 彻底失败时把原文当作摘要正文，保证用户至少能看到内容。
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from .llm_client import LLMCancelled, LLMError, chat
from .models import SummaryChapter, SummaryResult, SummarySegment
from .subtitle_parser import Segment, format_timestamp

logger = logging.getLogger(__name__)

# 输出上限。总结正文 + 章节列表通常远小于这个值，给足是为了避免 JSON 被截断。
MAX_OUTPUT_TOKENS = 8192

# 章节数量参考：按视频时长自适应，模型不一定会严格遵守，仅作为提示。
_SHORT_VIDEO_SECONDS = 15 * 60
_MEDIUM_VIDEO_SECONDS = 45 * 60


class SummaryError(Exception):
    """总结失败，message 可直接展示给用户。"""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass
class SummaryInput:
    """一次总结的输入。"""

    segments: list[Segment]
    title: str = "未命名视频"
    duration: Optional[int] = None
    uploader: Optional[str] = None
    platform: Optional[str] = None
    truncated: bool = False


@dataclass
class ParsedOutput:
    """模型输出解析后的中间结构。章节只带编号，还没有时间。"""

    tldr: str = ""
    overview: str = ""
    tags: list[str] = field(default_factory=list)
    chapters: list[dict[str, Any]] = field(default_factory=list)
    raw: str = ""


def _chapter_hint(duration: Optional[int]) -> str:
    """按视频时长给出章节数量的建议区间。"""
    if not duration:
        return "6 到 12 章"
    if duration < _SHORT_VIDEO_SECONDS:
        return "3 到 5 章"
    if duration < _MEDIUM_VIDEO_SECONDS:
        return "5 到 9 章"
    return "8 到 14 章"


def build_messages(data: SummaryInput) -> list[dict[str, str]]:
    """构造请求消息。

    关键约束都写进系统提示：只能引用给定编号、不要复述时间、编号不得出现在正文、必须输出 JSON。
    """
    body = "\n".join(f"[{segment.index}] {segment.text}" for segment in data.segments)
    chapters_hint = _chapter_hint(data.duration)

    duration_text = (
        f"视频总时长约 {format_timestamp(data.duration)}。" if data.duration else ""
    )
    uploader_text = f"作者：{data.uploader}。" if data.uploader else ""

    system = (
        "你是一个严谨的视频内容分析师。用户会给你一段带编号的字幕片段，"
        "编号形如 [0]、[1]。你的任务是帮助读者用最短时间掌握这个视频。\n\n"
        "必须遵守的规则：\n"
        f"1. 章节只允许从给定编号中挑选边界，输出 {chapters_hint}。"
        "每章用 start_index 表示「本章从哪个编号开始」。\n"
        "2. 绝对不要输出任何时间、时间戳或 mm:ss 之类的格式。时间由程序根据编号计算，"
        "你写了反而会算错。\n"
        "3. 只依据字幕内容作答，不要引入字幕里没有的信息，不要臆测。\n"
        "4. 如果字幕内容零散、重复或明显不完整，照实归纳，不要强行编造结构。\n"
        "5. 编号只是给程序用的内部标记，读者看不到它。除了 start_index 字段，"
        "tldr、overview、章节标题和要点里都不要出现 [0] 这类编号，也不要提「编号」二字，"
        "直接用你的话描述内容。\n"
        "6. 全部使用简体中文输出。\n\n"
        "只输出一个 JSON 对象，不要任何解释文字，不要用代码围栏包裹。字段如下：\n"
        "{\n"
        '  "tldr": "一句话结论，40 字以内，说清这个视频到底讲了什么",\n'
        '  "overview": "结构化摘要正文，用 Markdown 的 ## 小标题加要点列表组织，'
        '突出核心结论、论据和结论的适用条件，600-1200 字",\n'
        '  "tags": ["3 到 6 个主题标签"],\n'
        '  "chapters": [\n'
        '    {"start_index": 0, "title": "章节标题，20 字以内", "points": ["该章要点，2-4 条"]}\n'
        "  ]\n"
        "}\n\n"
        "注意：chapters 的第一项 start_index 必须是 0。"
    )

    user = (
        f"视频标题：{data.title}。{duration_text}{uploader_text}\n\n"
        "以下是字幕片段：\n\n"
        f"{body}\n\n"
        "请按前述要求输出 JSON。"
    )

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def _strip_code_fence(text: str) -> str:
    """剥掉 Markdown 代码围栏。

    模型经常无视「不要用围栏」的要求，包一层 ```json ... ```。
    """
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    # 去掉第一行（``` 或 ```json）与结尾的 ```
    lines = stripped.split("\n")
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip()


def _extract_json_object(text: str) -> Optional[str]:
    """从文本中提取最外层花括号包住的 JSON。

    做法是按括号配对着扫描，而不是简单的「第一个 { 到最后一个 }」：
    后者在模型先输出解释再输出 JSON 时会包含多余文本，导致解析失败。
    同时要跳过字符串字面量里的花括号，否则正文里出现 `{` 就会误判。
    """
    start = text.find("{")
    if start == -1:
        return None

    depth = 0
    in_string = False
    escaped = False
    for position in range(start, len(text)):
        char = text[position]

        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : position + 1]
    return None


def _as_text(value: Any) -> str:
    """把模型可能返回的非字符串字段安全转成字符串。"""
    if isinstance(value, str):
        return value.strip()
    if value is None:
        return ""
    if isinstance(value, (int, float, bool)):
        return str(value)
    return ""


def _as_string_list(value: Any, *, limit: int) -> list[str]:
    """把模型返回的列表字段归一成字符串列表。"""
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, list):
        items = value
    else:
        return []

    result: list[str] = []
    for item in items:
        text = _as_text(item)
        # 有些模型会返回 ["a", "b"] 之外的形式，如 {"point": "a"}
        if not text and isinstance(item, dict):
            text = _as_text(item.get("point") or item.get("text") or item.get("content"))
        if text:
            result.append(text)
        if len(result) >= limit:
            break
    return result


def parse_model_output(text: str) -> ParsedOutput:
    """解析模型输出。

    三层兜底，任何一层成功就返回：
    1. 直接 json.loads
    2. 剥掉代码围栏后再试
    3. 提取最外层花括号后再试
    全部失败时，把整段原文当作摘要正文返回，并记下 raw 供排查。
    """
    candidate = _strip_code_fence(text)

    parsed: Any = None
    for attempt in (candidate, _extract_json_object(candidate)):
        if not attempt:
            continue
        try:
            parsed = json.loads(attempt)
            break
        except (json.JSONDecodeError, TypeError):
            continue

    if not isinstance(parsed, dict):
        logger.warning("模型输出不是合法 JSON，降级为纯文本摘要（前 120 字：%s）", text[:120])
        return ParsedOutput(overview=text.strip(), raw=text)

    chapters: list[dict[str, Any]] = []
    raw_chapters = parsed.get("chapters")
    if isinstance(raw_chapters, list):
        for item in raw_chapters:
            if not isinstance(item, dict):
                continue
            index = item.get("start_index", item.get("index", item.get("start")))
            try:
                numeric = int(index)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                continue
            title = _as_text(item.get("title"))
            if not title:
                continue
            chapters.append(
                {
                    "start_index": numeric,
                    "title": title,
                    "points": _as_string_list(item.get("points"), limit=5),
                }
            )

    return ParsedOutput(
        tldr=_as_text(parsed.get("tldr")),
        overview=_as_text(parsed.get("overview")),
        tags=_as_string_list(parsed.get("tags"), limit=8),
        chapters=chapters,
        raw=text,
    )


def resolve_chapters(
    raw_chapters: list[dict[str, Any]],
    segments: list[Segment],
) -> list[SummaryChapter]:
    """把「起始编号」翻译成真实时间段。

    编号会被夹到合法范围，并强制单调递增，避免模型返回乱序或越界编号时
    出现时间倒流。每章的结束时间取下一条的起始时间，最后一章到字幕结尾。
    """
    if not segments or not raw_chapters:
        return []

    last_index = len(segments) - 1
    picked: list[tuple[int, dict[str, Any]]] = []
    for item in raw_chapters:
        index = max(0, min(int(item.get("start_index", 0)), last_index))
        # 保证严格递增：与前一条相同就跳到下一条
        if picked and index <= picked[-1][0]:
            index = min(picked[-1][0] + 1, last_index)
            if index <= picked[-1][0]:
                continue
        picked.append((index, item))

    # 第一项强制为 0，否则开头那段内容会没有归属
    if picked and picked[0][0] != 0:
        picked[0] = (0, picked[0][1])

    chapters: list[SummaryChapter] = []
    for position, (index, item) in enumerate(picked):
        next_index = picked[position + 1][0] if position + 1 < len(picked) else None
        end = segments[next_index].start if next_index is not None else segments[-1].end
        chapters.append(
            SummaryChapter(
                title=str(item.get("title") or f"第 {position + 1} 部分"),
                start=round(segments[index].start, 2),
                end=round(max(end, segments[index].start), 2),
                points=list(item.get("points") or []),
            )
        )
    return chapters


def to_summary_segments(segments: list[Segment]) -> list[SummarySegment]:
    """把语义段转成 API 模型，供前端做字幕对照。"""
    return [
        SummarySegment(start=round(s.start, 2), end=round(s.end, 2), text=s.text)
        for s in segments
    ]


def render_markdown(result: SummaryResult, *, title: str, url: str) -> str:
    """把总结渲染成可导出的 Markdown。

    章节标题里的时间用 mm:ss / hh:mm:ss，并附上带跳转参数的链接，
    让导出到笔记软件后仍能点回原视频。
    """
    lines: list[str] = [f"# {title}", ""]

    if result.tldr:
        lines += ["## 一句话结论", "", result.tldr, ""]

    if result.tags:
        lines += ["## 主题标签", "", " ".join(f"`{tag}`" for tag in result.tags), ""]

    if result.overview:
        lines += ["## 结构化摘要", "", result.overview, ""]

    if result.chapters:
        lines += ["## 章节大纲", ""]
        for chapter in result.chapters:
            stamp = format_timestamp(chapter.start)
            lines.append(f"### {stamp} {chapter.title}")
            lines.append("")
            for point in chapter.points:
                lines.append(f"- {point}")
            lines.append("")

    lines += ["---", ""]
    meta = [f"来源：{url}"]
    if result.subtitle_language:
        kind = "自动字幕" if result.subtitle_is_auto else "字幕"
        meta.append(f"{kind}语言：{result.subtitle_language}")
    if result.model:
        meta.append(f"生成模型：{result.model}")
    if result.truncated:
        meta.append("注意：字幕过长已截断，本总结仅覆盖视频前段")
    lines += meta
    return "\n".join(lines).strip() + "\n"


def run_summary(
    data: SummaryInput,
    *,
    should_cancel: Optional[Callable[[], bool]] = None,
    on_delta: Optional[Callable[[str], None]] = None,
) -> SummaryResult:
    """执行一次总结：调用模型、解析输出、回填时间戳。

    抛出 SummaryError 表示失败，其 message 可直接展示给用户；
    抛出 LLMCancelled 表示用户主动取消，上层应标记为「已取消」。
    """
    if not data.segments:
        raise SummaryError("没有可用于总结的字幕内容")

    messages = build_messages(data)
    try:
        reply = chat(
            messages,
            temperature=0.3,
            max_tokens=MAX_OUTPUT_TOKENS,
            should_cancel=should_cancel,
            on_delta=on_delta,
        )
    except LLMCancelled:
        raise
    except LLMError as exc:
        raise SummaryError(exc.message) from exc

    parsed = parse_model_output(reply.text)
    chapters = resolve_chapters(parsed.chapters, data.segments)

    # 模型若因输出上限被截断，结构化字段很可能不完整，必须如实告知用户
    truncated = data.truncated or reply.finish_reason == "length"
    if reply.finish_reason == "length":
        logger.warning("总结输出被 max_tokens 截断，结构化内容可能不完整")

    overview = parsed.overview
    if not overview and parsed.raw and not parsed.chapters:
        # parse_model_output 完全失败时 raw 里是原文，overview 已经装了原文，
        # 这里再兜一次，确保界面不会空白
        overview = parsed.raw.strip()

    if not overview and not chapters and not parsed.tldr:
        raise SummaryError("未能从模型输出中提取到有效内容，请重试")

    return SummaryResult(
        tldr=parsed.tldr,
        overview=overview,
        tags=parsed.tags,
        chapters=chapters,
        segments=to_summary_segments(data.segments),
        model=_current_model(),
        truncated=truncated,
        raw_output=parsed.raw if not overview else None,
    )


def _current_model() -> str:
    from .config import settings

    return settings.llm_model


def strip_markdown(text: str) -> str:
    """粗略去掉 Markdown 标记，用于生成纯文本预览（如 SSE 推送的片段）。"""
    return re.sub(r"[#*`>_~\[\]]", "", text).strip()