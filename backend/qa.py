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
# 单个时间点的片段。第三段可选：两段为 mm:ss，三段为 hh:mm:ss。
_TIME = r"(\d{1,3}):(\d{2})(?::(\d{2}))?"
_TIME_RE = re.compile(_TIME)

# 括号内可以是单点 [03:12]、区间 [03:12-03:40]、多点 [03:12, 05:40]。
# 分隔符覆盖模型常见写法：连字符、波浪线、中文「至/到」、逗号、顿号、分号。
_SEPARATOR = r"\s*(?:-|–|—|~|～|至|到|,|，|、|;|；)\s*"
_BRACKET_GROUP = rf"[\[【]\s*{_TIME}(?:{_SEPARATOR}{_TIME})*\s*[\]】]"

# 不带括号的裸时间点（"在 03:12 处"）。前后不能紧贴数字、冒号或方括号，
# 避免把 hh:mm:ss 拆开，或重复处理已经在括号里的时间。
_BARE_TIME = (
    r"(?<![\d:：\[【])(?P<b1>\d{1,3}):(?P<b2>\d{2})(?::(?P<b3>\d{2}))?(?![\d:：\]】])"
)

# 先匹配括号组，再匹配裸时间；二者互斥，所以一次 sub 就能处理完。
_CITATION_RE = re.compile(f"(?P<group>{_BRACKET_GROUP})|(?P<bare>{_BARE_TIME})")

# 引用落在字幕之外时允许的最大偏差（秒）。模型引用某句话时给的时间常常落在
# 段与段之间，几秒内的偏差可以放心吸附；超过这个距离说明大概率是编造的时间点，
# 与其渲染成一个看似合法、实际指错位置的链接，不如直接去掉。
CITATION_TOLERANCE_SECONDS = 15.0

# 被删除引用的占位符，规整完空白后再整体清除
_REMOVED = "\x00"

SYSTEM_PROMPT = (
    "你是一个视频内容助手。用户会先给你一段带真实时间戳的视频字幕，"
    "然后围绕这个视频提问。\n\n"
    "必须遵守的规则：\n"
    "1. 只依据给定字幕作答。字幕里没有提到的内容，直接说「字幕里没有提到」，"
    "不要用你的背景知识补全，也不要臆测。\n"
    "2. 当你引用了视频里的具体位置时，在句子里写上时间点，格式为 [mm:ss]，"
    "例如「作者在 [03:12] 提到……」。一个方括号只写一个时间点，多处引用就分别写；"
    "时间点必须来自给定字幕，不要自己编造。\n"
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


def _time_seconds(first: str, second: str, third: Optional[str]) -> Optional[int]:
    """把一个时间点还原成秒数。第三段缺省为 mm:ss，否则为 hh:mm:ss。

    秒（以及 hh:mm:ss 里的分）必须小于 60，否则「12:75」这类不是时间的写法会被误当成引用。
    """
    try:
        if third is None:
            if int(second) >= 60:
                return None
            return int(first) * 60 + int(second)
        if int(second) >= 60 or int(third) >= 60:
            return None
        return int(first) * 3600 + int(second) * 60 + int(third)
    except (TypeError, ValueError):
        return None


def _resolve_citation(
    seconds: float,
    segments: list[Segment],
    tolerance: float = CITATION_TOLERANCE_SECONDS,
) -> Optional[float]:
    """把引用吸附到字幕里真实存在的段落起点；偏差超过容差则返回 None。

    落在某段之内：直接取该段起点。
    落在段与段之间或视频两端之外：取距离最近的一段，距离按「到该段时间区间的距离」算，
    超过 `tolerance` 视为编造，丢弃。
    """
    for segment in segments:
        if segment.start <= seconds <= segment.end:
            return segment.start

    def distance(segment: Segment) -> float:
        if seconds < segment.start:
            return segment.start - seconds
        return seconds - segment.end

    nearest = min(segments, key=distance)
    if distance(nearest) > tolerance:
        return None
    return nearest.start


def normalize_citations(text: str, segments: list[Segment]) -> str:
    """校验并规整回答里的时间引用。

    识别四种写法：`[03:12]`、区间 `[03:12-03:40]`、多点 `[03:12, 05:40]`，
    以及不带括号的 `03:12`。规整规则：

    - 每个时间点各自校验并吸附到最近字幕段起点，统一输出为 `[mm:ss]`；
    - 区间拆成两个独立的时间点，用 `-` 连接；多点用 `、` 连接；吸附后重复的点只保留一个；
    - 超出容差（含越界）的括号引用整体删除，并清理遗留的多余空格与孤立标点；
    - 不带括号的裸时间只有落在某个字幕段之内才改写；否则可能只是正文里的普通钟点
      （如「下午 3:30」），保持原样不动。
    """
    if not text or not segments:
        return text

    def replace(match: re.Match[str]) -> str:
        if match.group("bare") is not None:
            first, second, third = match.group("b1"), match.group("b2"), match.group("b3")
            seconds = _time_seconds(first, second, third)
            if seconds is None:
                return match.group(0)
            snapped = _resolve_citation(seconds, segments, tolerance=0.0)
            if snapped is None:
                # 裸时间不一定是引用（可能是「下午 3:30」这类钟点），不在任何字幕段内就不碰
                return match.group(0)
            return f"[{format_timestamp(snapped)}]"

        raw = match.group("group")
        # 保留括号内各时间点之间的分隔符，用来判断是区间还是多点
        body = raw[1:-1]
        times = list(_TIME_RE.finditer(body))
        stamps: list[str] = []
        valid_count = 0
        for item in times:
            seconds = _time_seconds(item.group(1), item.group(2), item.group(3))
            if seconds is None:
                continue
            valid_count += 1
            snapped = _resolve_citation(seconds, segments)
            if snapped is None:
                logger.debug("丢弃超出容差的时间引用：%s", item.group(0))
                continue
            stamp = format_timestamp(snapped)
            if stamp not in stamps:
                stamps.append(stamp)

        if valid_count == 0:
            # 括号里根本不是合法时间（如 [12:75]），不是引用，保持原样
            return raw
        if not stamps:
            return _REMOVED

        is_range = len(times) == 2 and re.search(r"-|–|—|~|～|至|到", body[times[0].end() : times[1].start()])
        joiner = "-" if is_range else "、"
        return joiner.join(f"[{stamp}]" for stamp in stamps)

    result = _CITATION_RE.sub(replace, text)
    if _REMOVED not in result:
        return result
    return _tidy_removed(result)


def _tidy_removed(text: str) -> str:
    """清理被删除引用留下的痕迹：空的粗体壳、多余空格、紧贴标点或行首行尾的空格。"""
    # 模型常把引用写成 **[03:12]**，引用没了，只剩空的粗体标记
    text = re.sub(r"\*{2}[ \t]*\x00[ \t]*\*{2}", _REMOVED, text)

    # 行首、行尾、标点前的占位符连同空白一起删掉
    text = re.sub(r"^[ \t]*\x00(?:[ \t]*\x00)*[ \t]*", "", text, flags=re.M)
    text = re.sub(
        r"[ \t]*\x00(?:[ \t]*\x00)*[ \t]*(?=$|[\n，。！？；：、,.!?;:）)】」』])",
        "",
        text,
        flags=re.M,
    )

    # 其余位于句子中间：原来两侧有空白就保留一个空格，紧贴汉字的则直接并拢
    def join(match: re.Match[str]) -> str:
        return " " if re.search(r"[ \t]", match.group(0)) else ""

    text = re.sub(r"[ \t]*\x00(?:[ \t]*\x00)*[ \t]*", join, text)
    return text.replace(_REMOVED, "")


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
