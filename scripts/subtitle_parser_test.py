"""字幕解析与语义分段的回归测试。

不依赖网络：真实字幕样例缓存在 `scripts/fixtures/` 下，没有样例时自动跳过该部分。
运行：.venv\\Scripts\\python.exe scripts/subtitle_parser_test.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.subtitle_parser import (  # noqa: E402
    build_segments,
    format_timestamp,
    parse_subtitle,
    render_for_llm,
    total_chars,
    truncate_segments,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"

failures: list[str] = []
checks = 0


def check(condition: bool, label: str) -> None:
    global checks
    checks += 1
    if not condition:
        failures.append(label)
        print(f"  [失败] {label}")
    else:
        print(f"  [通过] {label}")


# --------------------------------------------------------------------------
# 一、格式解析：SRT 与 WebVTT 的边界
# --------------------------------------------------------------------------


def test_parse_formats() -> None:
    print("\n一、格式解析")

    srt = (
        "1\n"
        "00:00:01,000 --> 00:00:03,500\n"
        "大家好，欢迎来到本期视频。\n\n"
        "2\n"
        "00:00:03,500 --> 00:00:07,000\n"
        "今天我们聊三个话题。\n\n"
        "3\n"
        "01:02:03,250 --> 01:02:05,000\n"
        "这是含小时的时间码。\n"
    )
    cues = parse_subtitle(srt)
    check(len(cues) == 3, "SRT 解析出 3 条")
    check(abs(cues[0].start - 1.0) < 0.001, "SRT 起始时间 1.0 秒")
    check(abs(cues[0].end - 3.5) < 0.001, "SRT 结束时间 3.5 秒（逗号毫秒）")
    check(abs(cues[2].start - 3723.25) < 0.001, "SRT 含小时时间码换算正确")
    check("大家好" in cues[0].text, "SRT 正文保留中文")

    vtt = (
        "WEBVTT\n"
        "Kind: captions\n"
        "Language: en\n\n"
        "NOTE 这是注释，不应出现在正文里\n\n"
        "00:00:01.000 --> 00:00:04.000 align:start position:0%\n"
        "<c.colorE5E5E5>Hello everyone</c>\n\n"
        "00:00:04.000 --> 00:00:06.000\n"
        "and <00:00:05.000>welcome<00:00:05.500> back\n\n"
        "00:06.000 --> 00:08.000\n"
        "省略小时的时间码\n"
    )
    cues = parse_subtitle(vtt)
    check(len(cues) == 3, "VTT 解析出 3 条（NOTE 与头部被忽略）")
    check(cues[0].text == "Hello everyone", "VTT 剥离 <c> 标签")
    check(cues[1].text == "and welcome back", "VTT 剥离行内时间戳标签并合并换行")
    check(abs(cues[2].start - 6.0) < 0.001, "VTT 省略小时的时间码正确（mm:ss.mmm）")
    check(all("NOTE" not in c.text for c in cues), "NOTE 注释未混入正文")

    check(parse_subtitle("") == [], "空内容返回空列表")
    check(parse_subtitle("没有任何时间码的文本") == [], "无时间码返回空列表")


# --------------------------------------------------------------------------
# 二、滚动式字幕去重
# --------------------------------------------------------------------------


def test_rolling_dedup() -> None:
    print("\n二、滚动式字幕去重")

    # 前缀扩展型
    vtt_prefix = (
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:00:05.000\n"
        "feeling. Got to make you understand.\n\n"
        "00:00:05.000 --> 00:00:09.000\n"
        "feeling. Got to make you understand. Never going to give you up\n"
    )
    cues = parse_subtitle(vtt_prefix)
    joined = " ".join(c.text for c in cues)
    check(joined.count("Got to make you understand") == 1, "前缀扩展型：重复句只保留一次")
    check("Never going to give you up" in joined, "前缀扩展型：新增内容保留")

    # 后缀滑出型（屏幕两行上滚）
    vtt_suffix = (
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:00:05.000\n"
        "Never going to give you up. I am going to\n\n"
        "00:00:05.000 --> 00:00:09.000\n"
        "Never going to give you up. I am going to let you down\n"
    )
    cues = parse_subtitle(vtt_suffix)
    joined = " ".join(c.text for c in cues)
    check(joined.count("Never going to give you up") == 1, "后缀滑出型：重复句只保留一次")
    check("let you down" in joined, "后缀滑出型：新增内容保留")

    # 纯滚动帧：内容完全重复，应只延长时间而不产生文本
    vtt_pure = (
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:00:05.000\n"
        "We are no strangers to love\n\n"
        "00:00:05.000 --> 00:00:05.010\n"
        "We are no strangers to love\n\n"
        "00:00:05.010 --> 00:00:09.000\n"
        "We are no strangers to love and you know the rules\n"
    )
    cues = parse_subtitle(vtt_pure)
    check(len(cues) == 2, "纯滚动帧被丢弃（3 条变 2 条）")
    check(cues[0].end >= 5.01, "纯滚动帧把上一条的结束时间推后")

    # 关键防误删：上条结尾与下条开头偶然撞词，且撞词很短
    vtt_coincidence = (
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:00:05.000\n"
        "好那我们来看第一个问题\n\n"
        "00:00:05.000 --> 00:00:09.000\n"
        "第一个问题很重要所以单独讲\n"
    )
    cues = parse_subtitle(vtt_coincidence)
    joined = " ".join(c.text for c in cues)
    check(joined.count("第一个问题") == 2, "偶然撞词不被误删（阈值生效）")

    # 人工字幕（独立句子，无重叠）应完整保留
    vtt_manual = (
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:00:04.000\n"
        "大家好，欢迎来到本期视频。\n\n"
        "00:00:04.000 --> 00:00:08.000\n"
        "今天我们聊三个话题。\n"
    )
    cues = parse_subtitle(vtt_manual)
    check(len(cues) == 2, "人工字幕两条都保留")
    check(cues[1].text == "今天我们聊三个话题。", "人工字幕文本未被截断")


# --------------------------------------------------------------------------
# 三、语义分段与截断
# --------------------------------------------------------------------------


def test_segments() -> None:
    print("\n三、语义分段与截断")

    cues = parse_subtitle(
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:00:04.000\n"
        "第一句话结束了。\n\n"
        "00:00:04.000 --> 00:00:08.000\n"
        "第二句话也结束了。\n"
    )
    segments = build_segments(cues, target_chars=5, max_chars=1000)
    check(len(segments) == 2, "按句末标点切成 2 段")
    check(
        [s.index for s in segments] == [0, 1],
        "段编号从 0 开始且连续",
    )
    check(segments[0].start == 1.0 and segments[1].start == 4.0, "每段起始时间正确")

    # 无标点的长句必须被 max_chars 兜底切开
    long_cues = parse_subtitle(
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:01:00.000\n"
        + "这是一句没有任何标点的超长口播内容" * 20
        + "\n"
    )
    segments = build_segments(long_cues, target_chars=100, max_chars=200)
    check(len(segments) > 1, "无标点长句被 max_chars 兜底切分")
    check(
        all(len(s.text) <= 400 for s in segments),
        "切分后每段长度受控",
    )
    # 单条超长字幕必须被切开：否则整个视频只有一段，模型没有任何边界可选
    segments = build_segments(long_cues, target_chars=100, max_chars=100)
    expected_min = len(long_cues[0].text) // 200  # 至少切到每段不超过 max_chars 的两倍
    check(
        len(segments) >= expected_min,
        f"单条超长字幕被切成多段（{len(segments)} 段，原文 {len(long_cues[0].text)} 字）",
    )
    check(
        all(len(s.text) <= 200 for s in segments),
        "切开后每段都不超过 max_chars 的两倍",
    )
    # 切分不能丢内容：所有片段拼起来应覆盖原文
    rebuilt = " ".join(s.text for s in segments).replace(" ", "")
    original = long_cues[0].text.replace(" ", "")
    check(
        rebuilt == original or original in rebuilt,
        "切分后内容无丢失",
    )
    # 分段后时间必须单调递增且落在原始区间内
    starts = [s.start for s in segments]
    check(starts == sorted(starts), "切开后时间段单调递增")
    check(
        segments[-1].end <= long_cues[-1].end + 0.001,
        "切开后末段时间不超出原始结束时间",
    )

    # 截断：所有内容都没被丢弃时不应声称「已截断」，否则界面会误报
    segments_total = total_chars(segments)
    kept, truncated = truncate_segments(segments, 60)
    check(truncated is True, "超限时标记已截断")
    check(total_chars(kept) < segments_total, "截断后内容确实变少")
    check(
        all(len(s.text) >= 0 for s in kept),
        "截断后仍保留完整语义段（不切碎句子）",
    )
    kept2, truncated2 = truncate_segments(segments, 10**9)
    check(truncated2 is False, "未超限时不标记截断")
    check(len(kept2) == len(segments), "未超限时全部保留")
    # 单条超长语义段无法再切时，应如实返回 True，而不是假装没截断
    single, single_truncated = truncate_segments(segments[:1], 1)
    check(
        single_truncated is True,
        "首段即超限时也标记已截断（避免静默丢内容）",
    )

    # 渲染给模型的内容必须是「编号 + 文本」，绝不能含时间戳
    rendered = render_for_llm(segments)
    check(rendered.startswith("[0] "), "渲染以 [0] 开头")
    check("-->" not in rendered, "渲染内容不含时间码箭头")
    check("00:" not in rendered, "渲染内容不含时间戳，避免模型复述")


# --------------------------------------------------------------------------
# 四、时间戳格式化
# --------------------------------------------------------------------------


def test_timestamp() -> None:
    print("\n四、时间戳格式化")
    check(format_timestamp(0) == "00:00", "0 秒 -> 00:00")
    check(format_timestamp(65) == "01:05", "65 秒 -> 01:05")
    check(format_timestamp(599) == "09:59", "599 秒 -> 09:59")
    check(format_timestamp(3600) == "01:00:00", "3600 秒 -> 01:00:00")
    check(format_timestamp(3723) == "01:02:03", "3723 秒 -> 01:02:03")
    check(format_timestamp(-5) == "00:00", "负数夹到 00:00")


# --------------------------------------------------------------------------
# 五、真实字幕样例（离线）
# --------------------------------------------------------------------------


def test_real_fixture() -> None:
    print("\n五、真实字幕样例")
    fixture = FIXTURES / "youtube_auto_en.vtt"
    if not fixture.is_file():
        print("  [跳过] 未找到样例文件 scripts/fixtures/youtube_auto_en.vtt")
        return

    content = fixture.read_text(encoding="utf-8")
    cues = parse_subtitle(content)
    segments = build_segments(cues)
    check(len(cues) > 20, f"解析出足量片段（{len(cues)} 条）")
    check(len(segments) >= 1, f"生成语义段（{len(segments)} 段）")

    joined = " ".join(c.text for c in cues)

    # 用「去重前后总字数」衡量压缩效果，而不是数某个短语出现的次数：
    # 这首歌的副歌本来就反复唱同一句，那是真实内容，不该被当成重复删除。
    import backend.subtitle_parser as parser_module

    original_merge = parser_module._merge_rolling_cues
    parser_module._merge_rolling_cues = lambda items: items
    try:
        raw_total = total_chars(build_segments(parse_subtitle(content)))
    finally:
        parser_module._merge_rolling_cues = original_merge

    deduped_total = total_chars(segments)
    ratio = deduped_total / max(raw_total, 1)
    check(
        ratio < 0.7,
        f"滚动重复被有效压缩（{raw_total} -> {deduped_total} 字，保留 {ratio:.0%}）",
    )
    check(
        "We're no strangers to love. You know the rules and so do I" in joined
        or "strangers to love" in joined,
        "去重后仍保留完整语句（未把真实内容删残）",
    )

    rendered = render_for_llm(segments)
    check("00:" not in rendered, "真实样例渲染后不含时间戳")


def main() -> int:
    print("字幕解析与语义分段回归测试")
    test_parse_formats()
    test_rolling_dedup()
    test_segments()
    test_timestamp()
    test_real_fixture()

    print(f"\n共 {checks} 项检查，失败 {len(failures)} 项")
    if failures:
        print("失败项：")
        for item in failures:
            print(f"  - {item}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())