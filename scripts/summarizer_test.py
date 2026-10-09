"""总结模块回归测试：模型输出解析、章节时间回填、Markdown 渲染。

不需要联网，也不消耗模型额度：直接构造模型可能返回的各种文本形态。

运行：.venv\\Scripts\\python.exe scripts/summarizer_test.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import summarizer as summarizer_module  # noqa: E402
from backend.llm_client import LLMCancelled, LLMError, LLMReply  # noqa: E402
from backend.models import SummaryResult  # noqa: E402
from backend.subtitle_parser import Segment  # noqa: E402
from backend.summarizer import (  # noqa: E402
    SummaryError,
    SummaryInput,
    build_messages,
    clean_tags,
    parse_model_output,
    render_markdown,
    resolve_chapters,
    run_summary,
    strip_leaked_indexes,
)
from backend.timestamp_links import build_timestamp_url  # noqa: E402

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

    # 编号递减（模型乱序）：按编号重排，而不是把后一章平移
    chapters = resolve_chapters(
        [
            {"start_index": 5, "title": "先出现的靠后章", "points": []},
            {"start_index": 2, "title": "后出现的靠前章", "points": []},
        ],
        segments,
    )
    starts = [c.start for c in chapters]
    check(starts == sorted(starts), f"乱序编号被重排为递增（{starts}）")
    check(
        [c.title for c in chapters] == ["后出现的靠前章", "先出现的靠后章"],
        "乱序章节按真实位置重新排列，标题与时间保持对应",
    )
    check(starts[0] == 0.0 and starts[1] == 50.0, f"重排后首章从 0 开始、次章落在原编号 5（{starts}）")

    # 首章不是 0
    chapters = resolve_chapters(
        [{"start_index": 4, "title": "从中间开始", "points": []}],
        segments,
    )
    check(chapters[0].start == 0.0, "首章被强制从 0 秒开始，避免开头无归属")

    # 重复编号：只保留第一个，不再平移出一个虚假的章节
    chapters = resolve_chapters(
        [
            {"start_index": 2, "title": "A", "points": []},
            {"start_index": 2, "title": "B", "points": []},
            {"start_index": 2, "title": "C", "points": []},
        ],
        segments,
    )
    check(len(chapters) == 1 and chapters[0].title == "A", f"重复编号只保留第一项（{[c.title for c in chapters]}）")

    # 越界编号被夹到末尾后与前一章重复，同样只保留一个
    chapters = resolve_chapters(
        [
            {"start_index": 0, "title": "A", "points": []},
            {"start_index": 500, "title": "B", "points": []},
            {"start_index": 900, "title": "C", "points": []},
        ],
        segments,
    )
    check(len(chapters) == 2, f"多个越界编号夹到同一位置后去重（{len(chapters)}）")
    starts = [c.start for c in chapters]
    check(starts == sorted(set(starts)), f"去重后时间严格递增（{starts}）")

    # 章节时间段必须首尾相接，不能有空洞或倒流
    chapters = resolve_chapters(
        [
            {"start_index": 7, "title": "尾", "points": []},
            {"start_index": 0, "title": "头", "points": []},
            {"start_index": 3, "title": "中", "points": []},
        ],
        segments,
    )
    check(
        all(chapters[i].end == chapters[i + 1].start for i in range(len(chapters) - 1)),
        "每章结束时间等于下一章起始时间",
    )
    check(all(c.end >= c.start for c in chapters), "没有时间倒流的章节")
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


# --------------------------------------------------------------------------
# 十一、后处理：编号清洗与标签规整
# --------------------------------------------------------------------------


def test_cleaning() -> None:
    print("\n十一、泄漏编号清洗与标签规整")
    check(strip_leaked_indexes("这一段 [12] 讲了方法") == "这一段讲了方法", "清掉正文里的 [12]")
    check(strip_leaked_indexes("见【7】与[3]") == "见与", "全角与半角编号都能清掉")
    check(strip_leaked_indexes("在 [03:12] 提到") == "在 [03:12] 提到", "带冒号的时间引用不受影响")
    check(strip_leaked_indexes("") == "", "空串安全")

    tags = clean_tags(["AI", "ai", " #教程 ", "教程", "", "一个特别特别特别特别长的标签文字", "[3]", "A", "B", "C", "D", "E", "F", "G"])
    check(tags[0] == "AI" and tags.count("AI") == 1, "标签不区分大小写去重")
    check("教程" in tags and tags.count("教程") == 1, "去掉 # 与空白后去重")
    check(all(len(tag) <= 12 for tag in tags), "标签被限长")
    check("" not in tags and "3" not in tags, "空标签与纯编号标签被丢弃")
    check(len(tags) <= 8, f"标签最多保留 8 个（{len(tags)}）")


# --------------------------------------------------------------------------
# 十二、重试与 JSON 模式（用替身模拟模型）
# --------------------------------------------------------------------------

GOOD_JSON = json.dumps(
    {
        "tldr": "一句话 [3]",
        "overview": "## 摘要\n- 这里 [5] 有编号",
        "tags": ["AI", "ai", "教程"],
        "chapters": [
            {"start_index": 5, "title": "后半 [2]", "points": ["要点 [1]"]},
            {"start_index": 0, "title": "开头", "points": ["引入"]},
        ],
    },
    ensure_ascii=False,
)


def run_with_replies(replies: list[LLMReply | Exception]) -> tuple[SummaryResult | Exception, list[dict], list[str]]:
    """让 chat 依次返回给定回复；返回（结果或异常，每次调用的参数，重试原因）。"""
    calls: list[dict] = []
    retry_reasons: list[str] = []
    queue = list(replies)

    def fake_chat(messages, **kwargs):
        calls.append(kwargs)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    original = summarizer_module.chat
    summarizer_module.chat = fake_chat
    try:
        try:
            outcome = run_summary(
                SummaryInput(segments=make_segments(), title="t"),
                on_retry=retry_reasons.append,
            )
        except Exception as exc:  # noqa: BLE001 - 测试里要把异常也当结果返回
            outcome = exc
    finally:
        summarizer_module.chat = original
    return outcome, calls, retry_reasons


def test_retry_and_json_mode() -> None:
    print("\n十二、JSON 模式、自动重试与后处理")

    # 1. 一次成功：不重试，请求带 JSON 模式，结果经过后处理
    result, calls, reasons = run_with_replies([LLMReply(text=GOOD_JSON, finish_reason="stop")])
    check(isinstance(result, SummaryResult), "一次成功返回结果")
    check(len(calls) == 1 and reasons == [], "正常输出不触发重试")
    check(calls[0].get("json_mode") is True, "总结请求启用 JSON 输出模式")
    if isinstance(result, SummaryResult):
        check("[3]" not in result.tldr and result.tldr == "一句话", "tldr 里的泄漏编号被清掉")
        check("[5]" not in result.overview, "摘要里的泄漏编号被清掉")
        check(result.tags == ["AI", "教程"], f"标签去重（{result.tags}）")
        check([c.title for c in result.chapters] == ["开头", "后半"], f"章节排序且标题清洗（{[c.title for c in result.chapters]}）")
        check(result.chapters[1].points == ["要点"], "章节要点里的编号被清掉")

    # 2. 被 max_tokens 截断 → 重试一次，采用第二次的完整结果
    truncated_text = GOOD_JSON[: len(GOOD_JSON) // 2]
    result, calls, reasons = run_with_replies(
        [LLMReply(text=truncated_text, finish_reason="length"), LLMReply(text=GOOD_JSON, finish_reason="stop")]
    )
    check(len(calls) == 2, "输出被截断时自动重试 1 次")
    check(len(reasons) == 1 and "截断" in reasons[0], f"重试前上报原因（{reasons}）")
    check(isinstance(result, SummaryResult) and not result.truncated, "重试成功后不再标记为截断")
    check(isinstance(result, SummaryResult) and len(result.chapters) == 2, "采用重试后的完整章节")

    # 3. 第一次不是 JSON → 重试成功
    result, calls, reasons = run_with_replies(
        [LLMReply(text="完全不是 JSON 的纯文本", finish_reason="stop"), LLMReply(text=GOOD_JSON, finish_reason="stop")]
    )
    check(len(calls) == 2 and len(reasons) == 1 and "格式" in reasons[0], "格式不对时重试 1 次并说明原因")
    check(isinstance(result, SummaryResult) and len(result.chapters) == 2, "重试后拿到结构化章节")

    # 4. 两次都不是 JSON → 只重试 1 次，降级展示并如实提示
    result, calls, reasons = run_with_replies(
        [LLMReply(text="纯文本一", finish_reason="stop"), LLMReply(text="纯文本二", finish_reason="stop")]
    )
    check(len(calls) == 2, "最多只重试 1 次，不会无限重试")
    check(isinstance(result, SummaryResult) and "纯文本" in result.overview, "两次都失败时仍展示模型原文")
    check(isinstance(result, SummaryResult) and "没有按结构化格式" in result.overview, "降级展示时如实说明缺少章节与标签")
    check(isinstance(result, SummaryResult) and result.chapters == [] and result.tags == [], "降级时不伪造章节与标签")

    # 5. 两次都被截断 → 采用其中可解析的一份并标记截断
    result, calls, reasons = run_with_replies(
        [LLMReply(text=GOOD_JSON, finish_reason="length"), LLMReply(text=GOOD_JSON, finish_reason="length")]
    )
    check(len(calls) == 2, "持续截断同样只重试 1 次")
    check(isinstance(result, SummaryResult) and result.truncated, "最终仍被截断时如实标记")

    # 6. 重试那次调用失败 → 沿用首次可用输出，而不是整体报错
    result, calls, reasons = run_with_replies(
        [LLMReply(text=GOOD_JSON, finish_reason="length"), LLMError("重试时网络断开")]
    )
    check(isinstance(result, SummaryResult), "重试调用失败时沿用首次输出")

    # 7. 首次调用就失败 → 直接报错，不重试
    result, calls, reasons = run_with_replies([LLMError("鉴权失败")])
    check(isinstance(result, SummaryError) and "鉴权失败" in result.message, "首次调用失败直接抛 SummaryError")
    check(len(calls) == 1, "首次失败不重试")

    # 8. 取消不重试，原样抛出
    result, calls, reasons = run_with_replies([LLMCancelled()])
    check(isinstance(result, LLMCancelled) and len(calls) == 1, "取消信号原样抛出且不重试")


# --------------------------------------------------------------------------
# 十三、跳转链接与 Markdown 带链接
# --------------------------------------------------------------------------


def test_timestamp_links() -> None:
    print("\n十三、时间跳转链接")
    check(
        build_timestamp_url("https://www.youtube.com/watch?v=abc", 75) == "https://www.youtube.com/watch?v=abc&t=75s",
        "YouTube 链接保留 v 参数并追加 t=75s",
    )
    check(build_timestamp_url("https://youtu.be/abc", 5) == "https://youtu.be/abc?t=5s", "youtu.be 短链")
    check(
        build_timestamp_url("https://www.bilibili.com/video/BV1xx?p=2", 90) == "https://www.bilibili.com/video/BV1xx?p=2&t=90",
        "B站链接保留分 P 参数",
    )
    check(
        build_timestamp_url("https://www.youtube.com/watch?v=abc&t=10s", 75) == "https://www.youtube.com/watch?v=abc&t=75s",
        "已有 t 参数时被覆盖而不是重复",
    )
    check(build_timestamp_url("https://www.douyin.com/video/1", 5) is None, "抖音不支持定位，返回 None")
    check(build_timestamp_url("https://fakeyoutube.com/watch?v=1", 5) is None, "仿冒域名不被误判为 YouTube")
    check(build_timestamp_url("https://youtube.com.evil.cn/x", 5) is None, "域名后缀欺骗不被误判")
    check(build_timestamp_url("https://m.youtube.com/watch?v=1", 5) is not None, "子域名正常识别")
    check(build_timestamp_url("not a url", 5) is None, "非法地址返回 None")
    check(build_timestamp_url("javascript:alert(1)", 5) is None, "非 http(s) 协议返回 None")
    check(build_timestamp_url("https://youtu.be/abc", -3) == "https://youtu.be/abc?t=0s", "负数秒被夹到 0")


def test_markdown_links() -> None:
    print("\n十四、Markdown 导出带跳转链接")
    result = SummaryResult(
        chapters=resolve_chapters(
            [
                {"start_index": 0, "title": "开篇", "points": []},
                {"start_index": 5, "title": "主体", "points": []},
            ],
            make_segments(),
        )
    )
    yt = render_markdown(result, title="t", url="https://www.youtube.com/watch?v=abc")
    check("### [00:50](https://www.youtube.com/watch?v=abc&t=50s) 主体" in yt, "YouTube 章节标题带可点击链接")
    check("### [00:00](https://www.youtube.com/watch?v=abc&t=0s) 开篇" in yt, "首章同样带链接")

    bili = render_markdown(result, title="t", url="https://www.bilibili.com/video/BV1xx")
    check("[00:50](https://www.bilibili.com/video/BV1xx?t=50)" in bili, "B站章节带链接")

    dy = render_markdown(result, title="t", url="https://www.douyin.com/video/1")
    check("### 00:50 主体" in dy, "不支持的平台输出纯文本时间")
    check("](" not in dy.split("来源")[0], "不支持的平台章节里没有假链接")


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
    test_cleaning()
    test_retry_and_json_mode()
    test_timestamp_links()
    test_markdown_links()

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