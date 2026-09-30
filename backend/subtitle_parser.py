"""字幕解析与语义分段。

这是「AI 视频总结」的时间戳基础设施，解决一个核心问题：
**模型不能参与时间戳的计算，它一定会编。**

做法是把时间对齐拆成两半：

1. 本地解析字幕文件，拿到每个片段的真实起止时间（本模块负责）
2. 把片段合并成「语义段」并编号，只把「编号 + 文本」交给模型
3. 模型返回章节的起始编号，再由调用方映射回真实秒数

这样即使模型返回了不存在的编号，也只会被夹到合法范围内，
永远不会产生视频里不存在的时间点。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# 时间码。小时可选，因为 WebVTT 允许省略小时（如 00:02.000）；
# 毫秒分隔符可能是点（VTT）或逗号（SRT）。
_TS = r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})[.,](\d{1,3})"
_TIMECODE_RE = re.compile(rf"^\s*{_TS}\s*-->\s*{_TS}")

# 字幕里的排版标签：VTT 的 <c.class>、<00:00:01.000>，以及 ASS 的 {\an8}
_TAG_RE = re.compile(r"<[^>]*>|\{[^}]*\}")

# 句末标点，中英文都要覆盖。用来决定在哪里切断语义段。
_SENTENCE_END_RE = re.compile(r"[。！？!?…]+[\"'”’）)】」』]*\s*$")

# 语义段的目标与上限字数（按字符数，中文按字计）。
# 目标值偏小是有意的：段越小，模型能选到的章节边界越精确；
# 编号本身只占极少 token（每段约 6 字符），粒度细一点的代价可以忽略。
TARGET_SEGMENT_CHARS = 300
MAX_SEGMENT_CHARS = 600

# 判定「滚动式字幕重复」所需的最小重叠字符数。低于这个长度的重合
# 视为偶然撞词，不做删除，避免把真实内容吃掉。
ROLLING_OVERLAP_MIN_CHARS = 8


@dataclass
class Cue:
    """字幕文件里的一个原始时间片段。"""

    start: float
    end: float
    text: str


@dataclass
class Segment:
    """合并后的语义段。index 从 0 开始，是与模型交换的唯一标识。"""

    index: int
    start: float
    end: float
    text: str


def _groups_to_seconds(groups: tuple) -> float:
    """把时间码的四个捕获组（时/分/秒/毫秒）换算成秒。"""
    hour, minute, second, millis = groups
    # 毫秒位数不固定：".5" 表示 500ms，需要补零到三位
    millis_value = int(millis.ljust(3, "0")[:3])
    return int(hour or 0) * 3600 + int(minute) * 60 + int(second) + millis_value / 1000


def _clean_text(text: str) -> str:
    """去掉字幕里的排版标签并压缩空白。"""
    return re.sub(r"\s+", " ", _TAG_RE.sub("", text)).strip()


def _merge_rolling_cues(cues: list[Cue]) -> list[Cue]:
    """合并滚动式字幕的重复内容。

    YouTube 的自动字幕（ASR）是滚动式生成的：屏幕上固定显示两行，每说新内容就
    整体上滚一行。因此相邻 cue 的关系有两种，实测两种交替出现：

        前缀扩展：  "feeling. Got to make you understand."
                 -> "feeling. Got to make you understand. Never going to give you up"
        后缀滑出：  "...Never going to give you up. I'm going to"
                 -> "Never going to give you up. I'm going to"

    只判断前缀会漏掉第二种，实测仍会残留大量重复（"you say goodbye. you say goodbye."）。

    这里的做法是求「当前 cue 的开头」与「上一帧完整文本的结尾」的最长重叠，
    重叠部分视为已说过的内容，只保留其后新增的文本。两个独立句子的字幕
    不会产生这种重叠，因此人工字幕不受影响。
    """
    merged: list[Cue] = []
    previous = ""

    for cue in cues:
        text = cue.text
        if not text:
            continue

        # 只有足够长的重叠才算「滚动重复」。阈值不能省：上一条的结尾与下一条的
        # 开头偶然撞上一两个词是常事（如「我们看第一个问题」/「第一个问题很重要」），
        # 不设阈值就会把真实内容当重复删掉，导致字幕缺词。短句则要求整体重合。
        threshold = min(ROLLING_OVERLAP_MIN_CHARS, len(previous), len(text))
        overlap = 0
        for size in range(min(len(text), len(previous)), threshold - 1, -1):
            if text.startswith(previous[-size:]):
                overlap = size
                break

        delta = text[overlap:].strip()
        if delta:
            merged.append(Cue(start=cue.start, end=cue.end, text=delta))
        elif merged:
            # 纯滚动帧（内容全是重复）：不产生新文本，但它把上一条的结束时间推后
            merged[-1].end = max(merged[-1].end, cue.end)

        previous = text

    return merged


def parse_subtitle(content: str) -> list[Cue]:
    """把 SRT / VTT 正文解析成按时间排序的片段列表。

    解析策略是「找时间码行，再往下收集到下一个时间码为止的文本」，
    这样对 SRT 的序号行、WebVTT 的头部、NOTE 块、KIND/STYLE 块都天然免疫，
    不需要为每种格式单独写状态机。
    """
    cues: list[Cue] = []
    lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    index = 0
    while index < len(lines):
        match = _TIMECODE_RE.match(lines[index])
        if not match:
            index += 1
            continue

        groups = match.groups()
        start = _groups_to_seconds(groups[:4])
        end = _groups_to_seconds(groups[4:])
        index += 1

        collected: list[str] = []
        while index < len(lines):
            current = lines[index]
            # 遇到下一个时间码就结束本片段
            if _TIMECODE_RE.match(current):
                break
            if not current.strip():
                # 空行是 SRT 的片段分隔符，但 VTT 的正文里也可能有换行，
                # 因此只在已经收集到文本时才认为片段结束
                if collected:
                    break
                index += 1
                continue
            collected.append(current.strip())
            index += 1

        text = _clean_text(" ".join(collected))
        if text:
            cues.append(Cue(start=start, end=max(end, start), text=text))

    return _merge_rolling_cues(cues)


def _split_long_cue(cue: Cue, max_chars: int) -> list[Cue]:
    """把单条超长字幕切开，时间按字数比例分配。

    有些平台会把整段内容塞进一条字幕。此时若整段当作一个语义段，分段机制会
    完全失效——整个视频只有一段，模型没有任何边界可选。因此必须在这里切开。
    """
    if len(cue.text) <= max_chars:
        return [cue]

    pieces: list[str] = []
    remaining = cue.text
    while len(remaining) > max_chars:
        window = remaining[:max_chars]
        # 优先在标点处断开，其次在空格处，都没有才硬切
        cut = max(window.rfind(ch) for ch in "。！？；.!?;")
        if cut < max_chars // 2:
            cut = window.rfind(" ")
        if cut < max_chars // 2:
            cut = max_chars - 1
        pieces.append(remaining[: cut + 1].strip())
        remaining = remaining[cut + 1 :].lstrip()
    if remaining:
        pieces.append(remaining)

    total = sum(len(piece) for piece in pieces) or 1
    span = max(cue.end - cue.start, 0.0)
    result: list[Cue] = []
    cursor = cue.start
    for piece in pieces:
        duration = span * len(piece) / total
        result.append(Cue(start=cursor, end=cursor + duration, text=piece))
        cursor += duration
    return result


def build_segments(
    cues: list[Cue],
    *,
    target_chars: int = TARGET_SEGMENT_CHARS,
    max_chars: int = MAX_SEGMENT_CHARS,
) -> list[Segment]:
    """把时间片段合并成带编号的语义段。

    合并依据是句末标点而不是固定字数，让段边界尽量落在句子之间；
    再用 max_chars 兜底，避免没有标点的长句累积成一个超大段
    （口语字幕里长句连说几十秒很常见）。
    """
    # 先把超长单条切开，否则它会独占一整段，让分段形同虚设
    expanded: list[Cue] = []
    for cue in cues:
        expanded.extend(_split_long_cue(cue, max_chars))

    segments: list[Segment] = []
    buffer: list[str] = []
    start: float | None = None
    end = 0.0
    length = 0

    def flush() -> None:
        nonlocal buffer, start, end, length
        if buffer and start is not None:
            text = " ".join(buffer).strip()
            if text:
                segments.append(
                    Segment(index=len(segments), start=start, end=end, text=text)
                )
        buffer = []
        start = None
        end = 0.0
        length = 0

    for cue in expanded:
        if start is None:
            start = cue.start
        buffer.append(cue.text)
        end = max(cue.end, start)
        length += len(cue.text)

        if length >= max_chars:
            flush()
        elif length >= target_chars and _SENTENCE_END_RE.search(cue.text):
            flush()

    flush()
    return segments


def render_for_llm(segments: list[Segment]) -> str:
    """渲染成给模型的编号文本。

    这里刻意**不带时间戳**：把时间交给模型复述是编造时间戳的根源。
    """
    return "\n".join(f"[{segment.index}] {segment.text}" for segment in segments)


def truncate_segments(segments: list[Segment], max_chars: int) -> tuple[list[Segment], bool]:
    """按字符上限截断语义段，返回 (保留的段, 是否发生截断)。

    超长视频（数小时）的字幕可能超出模型的上下文预算，此时保留开头部分
    并如实标记已截断，而不是静默丢弃后半段。

    截断标记的口径是「有内容没能进入模型」：包括后面的段被整段丢弃，
    以及首段自身就超出预算却无法再切（切碎会破坏语义）两种情况。
    """
    if max_chars <= 0:
        return segments, False

    kept: list[Segment] = []
    used = 0
    for segment in segments:
        cost = len(segment.text)
        if kept and used + cost > max_chars:
            return kept, True
        kept.append(segment)
        used += cost

    return kept, used > max_chars


def format_timestamp(seconds: float) -> str:
    """秒数转 mm:ss 或 hh:mm:ss，用于界面与导出内容。"""
    total = max(0, int(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def total_chars(segments: list[Segment]) -> int:
    """语义段的总字符数，用于日志与截断判断。"""
    return sum(len(segment.text) for segment in segments)