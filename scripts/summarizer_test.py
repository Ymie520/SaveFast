"""总结模块回归测试：模型输出解析、章节时间回填、Markdown 渲染。

不需要联网，也不消耗模型额度：直接构造模型可能返回的各种文本形态。

运行：.venv\\Scripts\\python.exe scripts/summarizer_test.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.models import SummaryResult  # noqa: E402
from backend.subtitle_parser import Segment  # noqa: E402
from backend.summarizer import (  # noqa: E402
    SummaryInput,
    build_messages,
    parse_model_output,
    render_markdown,
    resolve_chapters,
)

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


def make_segments() -> list[Segment]:
    """造 10 段语义段，每段 10 秒，总计 0-100 秒。"""
    return [
        Segment(index=i, start=i * 10.0, end=(i + 1) * 10.0, text=f"第{i}段内容")
        for i in range(10)
    ]


# --------------------------------------------------------------------------
# 一、模型输出解析
# --------------------------------------------------------------------------


def test_parse_plain_json() -> None:
    print("\n一、标准 JSON 输出")
    payload = {
        "tldr": "讲了三件事",
        "overview": "## 核心\n- 第一点",
        "tags": ["AI", "教程"],
        "chapters": [
            {"start_index": 0, "title": "开篇", "points": ["引入话题"]},
            {"start_index": 4, "title": "主体", "points": ["展开讲解", "举例"]},
        ],
    }
    parsed = parse_model_output(json.dumps(payload, ensure_ascii=False))
    check(parsed.tldr == "讲了三件事", "解析出 tldr")
    check(parsed.overview.startswith("## 核心"), "解析出 overview")
    check(parsed.tags == ["AI", "教程"], "解析出 tags")
    check(len(parsed.chapters) == 2, "解析出 2 个章节")
    check(parsed.chapters[1]["start_index"] == 4, "解析出章节起始编号")
    check(parsed.chapters[1]["points"] == ["展开讲解", "举例"], "解析出章节要点")


def test_parse_with_code_fence() -> None:
    print("\n二、被代码围栏包裹的输出")
    text = '```json\n{"tldr": "围栏里的内容", "chapters": []}\n```'
    parsed = parse_model_output(text)
    check(parsed.tldr == "围栏里的内容", "剥掉 ```json 围栏后正常解析")

    text2 = '```\n{"tldr": "无语言标记", "chapters": []}\n```'
    parsed2 = parse_model_output(text2)
    check(parsed2.tldr == "无语言标记", "剥掉无语言标记的围栏")


def test_parse_with_leading_text() -> None:
    print("\n三、JSON 前后混有解释文字")
    text = (
        "好的，我来分析这个视频。\n\n"
        '{"tldr": "混有前言", "chapters": [{"start_index": 0, "title": "开头", "points": ["a"]}]}\n\n'
        "以上就是总结，希望有帮助。"
    )
    parsed = parse_model_output(text)
    check(parsed.tldr == "混有前言", "跳过 JSON 前的解释文字")
    check(len(parsed.chapters) == 1, "跳过 JSON 后的多余文字")


def test_parse_braces_inside_string() -> None:
    print("\n四、正文里含花括号（易误判）")
    # 如果实现用「第一个 { 到最后一个 }」，这里会把后面的解释文字也吞进去。
    # 同时字符串里的花括号不能被当成结构结束。
    text = (
        '{"tldr": "含花括号 { 与 } 的正文", '
        '"overview": "代码示例：if (x) { return } 结束", '
        '"chapters": [{"start_index": 0, "title": "示例", "points": ["用 { } 表示块"]}]}'
    )
    parsed = parse_model_output(text)
    check(parsed.tldr == "含花括号 { 与 } 的正文", "字符串里的花括号不影响解析")
    check("return" in parsed.overview, "overview 内容完整")
    check(len(parsed.chapters) == 1, "章节结构正确")


def test_parse_tolerates_bad_types() -> None:
    print("\n五、字段类型异常的容错")
    text = json.dumps(
        {
            "tldr": None,
            "overview": {"nested": "不该是对象"},
            "tags": "单个字符串而非数组",
            "chapters": [
                {"start_index": "3", "title": "字符串编号"},
                {"start_index": 1, "title": ""},
                {"start_index": "abc", "title": "非法编号"},
                "这不是对象",
            ],
        }
    )
    parsed = parse_model_output(text)
    check(parsed.tldr == "", "None 的 tldr 归一成空字符串")
    check(parsed.overview == "", "对象类型的 overview 归一成空字符串")
    check(parsed.tags == ["单个字符串而非数组"], "字符串 tags 被包装成列表")
    check(len(parsed.chapters) == 1, "只保留有标题且编号合法的章节")
    check(parsed.chapters[0]["start_index"] == 3, "字符串编号被转成整数")


def test_parse_total_failure() -> None:
    print("\n六、完全无法解析时的兜底")
    text = "这个模型完全没有按格式输出，就是一段普通的中文说明。" * 3
    parsed = parse_model_output(text)
    check(parsed.chapters == [], "无法解析时章节为空")
    check(parsed.overview == text.strip(), "原文被当作摘要正文保留，界面不至于空白")
    check(parsed.raw == text, "保留 raw 便于排查")


# --------------------------------------------------------------------------
# 七、章节时间回填
# --------------------------------------------------------------------------


def test_resolve_chapters() -> None:
    print("\n七、章节时间回填")
    segments = make_segments()

    chapters = resolve_chapters(
        [
            {"start_index": 0, "title": "第一章", "points": []},
            {"start_index": 3, "title": "第二章", "points": []},
        ],
        segments,
    )
    check(len(chapters) == 2, "回填出 2 章")
    check(chapters[0].start == 0.0, "第一章从 0 秒开始")
    check(chapters[0].end == 30.0, "第一章结束时间等于下一章起始时间")
    check(chapters[1].start == 30.0, "第二章从第 3 段的时间开始")
    check(chapters[1].end == 100.0, "最后一章结束于字幕结尾")


def test_resolve_out_of_range() -> None:
    print("\n八、越界与乱序编号")
    segments = make_segments()

    # 编号远超范围
    chapters = resolve_chapters(
        [
            {"start_index": 0, "title": "A", "points": []},
            {"start_index": 999, "title": "B", "points": []},
        ],
        segments,
    )
    check(chapters[-1].start <= segments[-1].start, "越界编号被夹到合法范围")

    # 编号递减（模型乱序）
    chapters = resolve_chapters(
        [
            {"start_index": 5, "title": "先出现的靠后章", "points": []},
            {"start_index": 2, "title": "后出现的靠前章", "points": []},
        ],
        segments,
    )
    starts = [c.start for c in chapters]
    check(starts == sorted(starts), f"乱序编号被强制单调递增（{starts}）")

    # 首章不是 0
    chapters = resolve_chapters(
        [{"start_index": 4, "title": "从中间开始", "points": []}],
        segments,
    )
    check(chapters[0].start == 0.0, "首章被强制从 0 秒开始，避免开头无归属")

    # 重复编号
    chapters = resolve_chapters(
        [
            {"start_index": 2, "title": "A", "points": []},
            {"start_index": 2, "title": "B", "points": []},
            {"start_index": 2, "title": "C", "points": []},
        ],
        segments,
    )
    starts = [c.start for c in chapters]
    check(starts == sorted(set(starts)), f"重复编号被去重（{starts}）")

    check(resolve_chapters([], segments) == [], "空章节列表返回空")
    check(resolve_chapters([{"start_index": 0, "title": "x"}], []) == [], "空字幕返回空")


# --------------------------------------------------------------------------
# 九、提示词
# --------------------------------------------------------------------------


def test_prompt() -> None:
    print("\n九、提示词构造")
    data = SummaryInput(
        segments=make_segments()[:3],
        title="测试视频",
        duration=1800,
        uploader="某UP主",
    )
    messages = build_messages(data)
    system = messages[0]["content"]
    user = messages[1]["content"]

    check(len(messages) == 2, "构造出 system 与 user 两条消息")
    check("start_index" in system, "系统提示里给出 start_index 字段说明")
    check("不要输出任何时间" in system, "系统提示明确禁止模型输出时间戳")
    check("[0]" in user and "[2]" in user, "用户消息里带上了编号字幕")
    check("-->" not in user, "喂给模型的字幕不含时间码")
    check("测试视频" in user, "用户消息里带上标题")
    check("某UP主" in user, "用户消息里带上作者")

    # 章节数量提示应随时长变化
    short = build_messages(SummaryInput(segments=make_segments()[:2], duration=300))
    long = build_messages(SummaryInput(segments=make_segments()[:2], duration=3 * 3600))
    check("3 到 5 章" in short[0]["content"], "短视频提示较少章节")
    check("8 到 14 章" in long[0]["content"], "长视频提示较多章节")


# --------------------------------------------------------------------------
# 十、Markdown 渲染
# --------------------------------------------------------------------------


def test_render_markdown() -> None:
    print("\n十、Markdown 渲染")
    result = SummaryResult(
        tldr="一句话结论",
        overview="## 摘要\n\n- 要点一",
        tags=["AI", "教程"],
        chapters=resolve_chapters(
            [
                {"start_index": 0, "title": "开篇", "points": ["引入"]},
                {"start_index": 5, "title": "主体", "points": ["讲解", "举例"]},
            ],
            make_segments(),
        ),
        subtitle_language="zh-Hans",
        subtitle_is_auto=False,
        model="qwen3.8-flash",
    )
    markdown = render_markdown(result, title="我的视频", url="https://example.com/v")

    check("# 我的视频" in markdown, "含标题")
    check("一句话结论" in markdown, "含结论小节")
    check("`AI`" in markdown, "标签渲染成行内代码")
    check("### 00:00 开篇" in markdown, "章节标题含 mm:ss 时间")
    check("### 00:50 主体" in markdown, "章节时间随编号正确换算")
    check("- 讲解" in markdown, "章节要点渲染成列表")
    check("https://example.com/v" in markdown, "含来源链接")
    check("qwen3.8-flash" in markdown, "含生成模型")

    # 截断提示必须出现，否则用户会以为总结覆盖了全片
    truncated = SummaryResult(tldr="x", truncated=True)
    md2 = render_markdown(truncated, title="t", url="u")
    check("已截断" in md2, "截断时如实提示")

    # 超过一小时的章节时间应是 hh:mm:ss
    long_result = SummaryResult(
        chapters=resolve_chapters(
            [{"start_index": 0, "title": "开头", "points": []}],
            [Segment(index=0, start=3900.0, end=4000.0, text="x")],
        )
    )
    md3 = render_markdown(long_result, title="t", url="u")
    check("01:05:00" in md3, "超过一小时用 hh:mm:ss 格式")


def main() -> int:
    print("总结模块回归测试")
    test_parse_plain_json()
    test_parse_with_code_fence()
    test_parse_with_leading_text()
    test_parse_braces_inside_string()
    test_parse_tolerates_bad_types()
    test_parse_total_failure()
    test_resolve_chapters()
    test_resolve_out_of_range()
    test_prompt()
    test_render_markdown()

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