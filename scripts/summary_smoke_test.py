"""AI 视频总结端到端冒烟测试。

不联网、不消耗模型额度：用本地假 SSE 服务替代百炼，用固定字幕替代 yt-dlp 取字幕。
真实跑通「创建任务 -> 取字幕 -> 分段 -> 调模型 -> 解析 -> 回填时间 -> 落盘 -> 读取结果」
整条链路，并覆盖取消、失败、重试与删除。

运行：.venv\\Scripts\\python.exe scripts/summary_smoke_test.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import shutil
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import HTTPException  # noqa: E402

from backend import auth, billing_store, database
from backend import jobs as jobs_module  # noqa: E402
from backend import ytdlp_service  # noqa: E402
from backend.config import settings  # noqa: E402
from backend.models import JobKind, JobStatus, SummaryRequest  # noqa: E402
from backend.routers import summaries as summaries_router  # noqa: E402

class FakeRequest:
    def __init__(self, token: str) -> None:
        self.cookies = {settings.session_cookie_name: token}
        self.headers = {}
        self.client = type("Client", (), {"host": "127.0.0.1"})()


TEST_REQUEST: FakeRequest

failures: list[str] = []
checks = 0

# 在 main() 用假实现替换之前先抓住真函数：「字幕类型降级」用例需要验证真实逻辑。
REAL_EXTRACT_BEST_SUBTITLE = ytdlp_service.extract_best_subtitle


def check(condition: bool, label: str) -> None:
    global checks
    checks += 1
    if not condition:
        failures.append(label)
        print(f"  [失败] {label}")
    else:
        print(f"  [通过] {label}")


# --------------------------------------------------------------------------
# 假模型服务
# --------------------------------------------------------------------------

MODEL_REPLY = {
    "tldr": "这个视频讲了三件事：先介绍背景，再展开方法，最后给出实践建议。",
    "overview": "## 背景\n\n- 说明为什么需要这个方法\n\n## 方法\n\n- 分三步推进",
    "tags": ["方法论", "效率", "实践"],
    # 故意选中间与末尾的编号，验证时间回填用的是真实字幕时间
    "chapters": [
        {"start_index": 0, "title": "开篇背景", "points": ["问题引入", "范围说明"]},
        {"start_index": 5, "title": "方法展开", "points": ["第一步", "第二步"]},
        {"start_index": 12, "title": "实践建议", "points": ["落地要点"]},
    ],
}

llm_requests: list[dict] = []
llm_status = {"code": 200}


class _LLMHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        try:
            llm_requests.append(json.loads(self.rfile.read(length) or b"{}"))
        except json.JSONDecodeError:
            llm_requests.append({})

        if llm_status["code"] != 200:
            body = json.dumps({"error": {"message": "boom"}}).encode()
            self.send_response(llm_status["code"])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

        # 把 JSON 拆成多个增量帧，模拟真实的流式输出
        text = json.dumps(MODEL_REPLY, ensure_ascii=False)
        step = max(1, len(text) // 6)
        for start in range(0, len(text), step):
            chunk = text[start : start + step]
            frame = {
                "choices": [{"index": 0, "delta": {"content": chunk}, "finish_reason": None}],
            }
            self.wfile.write(f"data: {json.dumps(frame, ensure_ascii=False)}\n\n".encode())
            self.wfile.flush()

        stop = {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
        self.wfile.write(f"data: {json.dumps(stop)}\n\n".encode())
        # 真实的 usage 终结帧：choices 为空
        usage = {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 50}}
        self.wfile.write(f"data: {json.dumps(usage)}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()

    def log_message(self, *args) -> None:
        return


# --------------------------------------------------------------------------
# 假字幕
# --------------------------------------------------------------------------

# 假字幕：300 句、每句约 30 字，总计约 9000 字，时长 600 秒。
# 这个长度是刻意选的：按 300 字的语义段目标切分后能得到二十多个段，
# 模型返回的 start_index=5 / 12 才有真实意义，能验证时间回填不是照抄。
FAKE_SUBTITLE_VTT = "WEBVTT\n\n" + "\n\n".join(
    f"00:{i * 2 // 60:02d}:{i * 2 % 60:02d}.000 --> "
    f"00:{(i * 2 + 1) // 60:02d}:{(i * 2 + 1) % 60:02d}.000\n"
    f"这是第 {i + 1} 句字幕内容，用来验证总结链路的时间回填是否正确。"
    for i in range(300)
)

FAKE_DURATION = 600


def make_fake_subtitle(language: str = "zh-Hans", is_auto: bool = False):
    return ytdlp_service.SubtitleResult(
        title="测试视频标题",
        language=language,
        is_auto=is_auto,
        format="vtt",
        content=FAKE_SUBTITLE_VTT,
    )


def wait_terminal(job, timeout: float = 30.0) -> None:
    """轮询等待任务进入终态。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if job.is_terminal():
            return
        time.sleep(0.05)
    raise AssertionError(f"任务在 {timeout}s 内未结束，当前状态 {job.snapshot().status}")


# --------------------------------------------------------------------------
# 用例
# --------------------------------------------------------------------------


def test_happy_path() -> None:
    print("\n一、完整链路（成功）")
    llm_requests.clear()

    request = SummaryRequest(
        url="https://example.com/video/1",
        title="测试视频标题",
        platform="Youtube",
        duration=FAKE_DURATION,
        uploader="测试作者",
    )
    created = asyncio.run(summaries_router.create_summary(request, TEST_REQUEST))
    job = jobs_module.registry.get(created.job_id)
    check(job is not None, "任务已创建")
    check(job.kind is JobKind.SUMMARY, "任务类型为 summary")
    check(job.output_dir.parent.name == "summaries", f"产物落在 summaries 目录（{job.output_dir}）")

    wait_terminal(job)
    snapshot = job.snapshot()
    check(snapshot.status is JobStatus.FINISHED, f"任务完成（状态 {snapshot.status.value}）")
    check(snapshot.stage is None, "终态不残留阶段文案")
    check(snapshot.progress == 100.0, "终态进度为 100")

    result = asyncio.run(summaries_router.get_summary(created.job_id, TEST_REQUEST))
    check(result.tldr.startswith("这个视频讲了三件事"), "拿到一句话结论")
    check(result.overview.startswith("## 背景"), "拿到结构化摘要")
    check(result.tags == ["方法论", "效率", "实践"], "拿到主题标签")
    check(len(result.chapters) == 3, f"拿到 3 个章节（实际 {len(result.chapters)}）")

    # 关键验证：章节时间是本地按字幕时间表算出来的，不是模型给的
    starts = [c.start for c in result.chapters]
    check(starts[0] == 0.0, "首章从 0 秒开始")
    check(starts == sorted(starts), f"章节时间单调递增（{starts}）")
    check(all(c.end >= c.start for c in result.chapters), "每章结束时间不早于开始时间")
    check(result.chapters[-1].end <= FAKE_DURATION + 1.0, "末章不超出视频时长")
    check(
        len(result.chapters) >= 2
        and result.chapters[1].start > 0.0
        and all(
            result.chapters[i + 1].start > result.chapters[i].start
            for i in range(len(result.chapters) - 1)
        ),
        "各章起始时间来自字幕时间表且逐章递增（非模型编造）",
    )
    check(result.subtitle_language == "zh-Hans", "记录字幕语言")
    check(result.subtitle_is_auto is False, "记录字幕是否为自动生成")
    check(result.model == settings.llm_model, "记录所用模型")
    check(len(result.segments) > 0, f"字幕对照已附带（{len(result.segments)} 段）")

    # 喂给模型的必须是编号文本，不能含时间戳
    check(len(llm_requests) == 1, "只调用一次模型")
    payload_text = json.dumps(llm_requests[0], ensure_ascii=False)
    check("[0]" in payload_text, "请求里含编号字幕")
    check("-->" not in payload_text, "请求里不含时间码（避免模型复述时间）")

    # 落盘校验
    summary_file = job.output_dir / "summary.json"
    check(summary_file.is_file(), "总结结果已落盘 summary.json")
    persisted = json.loads(summary_file.read_text(encoding="utf-8"))
    check(persisted["tldr"] == result.tldr, "落盘内容与返回一致")
    check((job.output_dir / "job.json").is_file(), "job.json 同时存在")

    _remember(job)


def test_markdown_export() -> None:
    print("\n二、Markdown 导出")
    job = _last_finished_job()
    response = asyncio.run(summaries_router.export_summary_markdown(job.id, TEST_REQUEST))
    body = response.body.decode("utf-8")
    check("# 测试视频标题" in body, "含标题")
    check("一句话结论" in body, "含结论小节")
    check("## 章节大纲" in body, "含章节大纲")
    check("### 00:00 开篇背景" in body, "章节时间正确换算成 mm:ss")
    check("`方法论`" in body, "标签渲染成行内代码")
    check("来源：" in body, "含来源链接")
    disposition = response.headers.get("content-disposition", "")
    check("UTF-8''" in disposition, "文件名按 RFC 5987 编码，中文不乱码")


def test_result_reload_from_disk() -> None:
    print("\n三、结果从磁盘重新加载")
    job = _last_finished_job()
    # 清掉内存副本，模拟进程重启后的冷读
    with job._lock:
        job.summary_result = None
    result = jobs_module.registry.summary_result(job)
    check(result is not None, "能从 summary.json 冷读结果")
    check(len(result.chapters) == 3, "冷读后章节完整")


def test_auto_subtitle_fallback() -> None:
    print("\n四、字幕类型自动降级")
    calls: list[tuple] = []
    # main() 为了跑通整条链路把 extract_best_subtitle 换成了假实现，
    # 这个用例要验证的正是它的真实逻辑，所以先换回真函数。
    patched_best = ytdlp_service.extract_best_subtitle
    original_extract = ytdlp_service.extract_subtitle
    ytdlp_service.extract_best_subtitle = REAL_EXTRACT_BEST_SUBTITLE

    def fake_extract(url, language=None, is_auto=False, output_format="vtt"):
        calls.append((language, is_auto))
        # 人工字幕始终失败，自动字幕成功：验证会退到另一种类型
        if not is_auto:
            raise ytdlp_service.SubtitleError("该视频没有可用的人工字幕")
        return make_fake_subtitle(is_auto=True)

    # extract_best_subtitle 内部调用的是模块级 extract_subtitle，直接替换它
    ytdlp_service.extract_subtitle = fake_extract
    try:
        result = ytdlp_service.extract_best_subtitle("https://example.com/v", None, False, "vtt")
        check(result.is_auto is True, "人工字幕缺失时退到自动字幕")
        check(calls == [(None, False), (None, True)], f"最多两次尝试（实际 {calls}）")

        calls.clear()
        # 用户点名语言时不应换轨道
        try:
            ytdlp_service.extract_best_subtitle("https://example.com/v", "zh-Hans", False, "vtt")
            check(False, "指定语言且失败时应抛错")
        except ytdlp_service.SubtitleError:
            check(len(calls) == 1, "指定语言时不尝试其它轨道")
    finally:
        ytdlp_service.extract_subtitle = original_extract
        ytdlp_service.extract_best_subtitle = patched_best


def test_failure_paths() -> None:
    print("\n五、失败路径（模型报错 / 无字幕）")

    # 模型返回 401
    llm_status["code"] = 401
    try:
        created = asyncio.run(
            summaries_router.create_summary(SummaryRequest(url="https://example.com/video/2"), TEST_REQUEST)
        )
        job = jobs_module.registry.get(created.job_id)
        wait_terminal(job)
        snapshot = job.snapshot()
        check(snapshot.status is JobStatus.ERROR, "模型报错时任务置为失败")
        check("鉴权" in (snapshot.error or ""), f"错误信息可读（{snapshot.error}）")
        check(snapshot.stage is None, "失败后不残留阶段文案")

        try:
            asyncio.run(summaries_router.get_summary(created.job_id, TEST_REQUEST))
            check(False, "失败任务读取结果应报错")
        except HTTPException as exc:
            check(exc.status_code == 409, f"读取失败任务返回 409（实际 {exc.status_code}）")
    finally:
        llm_status["code"] = 200

    # 无字幕
    original = ytdlp_service.extract_best_subtitle

    def no_subtitle(*args, **kwargs):
        raise ytdlp_service.SubtitleError("该视频没有可用的人工字幕")

    ytdlp_service.extract_best_subtitle = no_subtitle
    try:
        created = asyncio.run(
            summaries_router.create_summary(
                SummaryRequest(url="https://www.bilibili.com/video/BV1xx", platform="BiliBili"),
                TEST_REQUEST,
            )
        )
        job = jobs_module.registry.get(created.job_id)
        wait_terminal(job)
        snapshot = job.snapshot()
        check(snapshot.status is JobStatus.ERROR, "无字幕时任务置为失败")
        check(
            "BILIBILI_COOKIE" in (snapshot.error or ""),
            "B站 无字幕时指出需要配置 Cookie",
        )
    finally:
        ytdlp_service.extract_best_subtitle = original


def test_cancel() -> None:
    print("\n六、取消")
    # 让模型慢一点，确保能赶上取消
    original_post = _LLMHandler.do_POST

    def slow_post(self):  # noqa: ANN001
        time.sleep(1.5)
        original_post(self)

    _LLMHandler.do_POST = slow_post
    try:
        created = asyncio.run(
            summaries_router.create_summary(SummaryRequest(url="https://example.com/video/3"), TEST_REQUEST)
        )
        job = jobs_module.registry.get(created.job_id)
        # 等到进入调模型阶段再取消
        deadline = time.time() + 10
        while time.time() < deadline and job.snapshot().status is not JobStatus.SUMMARIZING:
            time.sleep(0.05)
        check(job.snapshot().status is JobStatus.SUMMARIZING, "任务进入生成阶段")
        jobs_module.registry.cancel(created.job_id)
        wait_terminal(job)
        snapshot = job.snapshot()
        check(snapshot.status is JobStatus.CANCELLED, f"任务被取消（{snapshot.status.value}）")
        check(snapshot.stage is None, "取消后不残留阶段文案")
        check(snapshot.progress is None, "取消后进度置空，避免显示假的 100%")
    finally:
        _LLMHandler.do_POST = original_post


def test_delete_and_reload() -> None:
    print("\n七、删除与重启恢复")
    created = asyncio.run(
        summaries_router.create_summary(SummaryRequest(url="https://example.com/video/4"), TEST_REQUEST)
    )
    job = jobs_module.registry.get(created.job_id)
    wait_terminal(job)
    output_dir = job.output_dir
    check(output_dir.is_dir(), "产物目录存在")

    deleted = jobs_module.registry.delete(created.job_id)
    check(deleted is True, "删除返回成功")
    check(jobs_module.registry.get(created.job_id) is None, "注册表中已移除")
    check(not output_dir.is_dir(), "磁盘产物目录已清理")

    # 重启恢复：新建一个注册表扫描磁盘
    fresh = jobs_module.JobRegistry()
    fresh.startup()
    try:
        loaded = fresh.get(created.job_id)
        check(loaded is None, "已删除的任务不会在重启后被恢复")
        # 之前那个成功任务应能被恢复
        previous = _last_finished_job()
        check(fresh.get(previous.id) is not None, "已完成任务在重启后能被恢复")
    finally:
        fresh.shutdown()


def test_registry_isolated_for_summaries() -> None:
    print("\n八、与下载任务共存")
    created = asyncio.run(
        summaries_router.create_summary(SummaryRequest(url="https://example.com/video/5"), TEST_REQUEST)
    )
    job = jobs_module.registry.get(created.job_id)
    wait_terminal(job)
    listing = jobs_module.registry.list_all("summary-smoke-user")
    kinds = {item.kind for item in listing}
    check(JobKind.SUMMARY in kinds, "列表里能看到总结任务")
    check(
        all(item.stage is None for item in listing if item.status.value != "summarizing"),
        "列表中的非进行中任务不带阶段文案",
    )


_finished_cache: dict[str, object] = {}


def _last_finished_job():
    if "job" not in _finished_cache:
        raise AssertionError("尚未产生成功的总结任务")
    return _finished_cache["job"]


def _remember(job) -> None:
    _finished_cache["job"] = job


def main() -> int:
    global TEST_REQUEST
    print("AI 视频总结端到端冒烟测试（本地假模型 + 假字幕，无需联网）")

    old_database = settings.database_path
    temp_database_dir = Path(tempfile.mkdtemp(prefix="savefast-summary-test-"))
    settings.database_path = temp_database_dir / "summary.sqlite3"
    database.init_db()
    database.create_user(user_id="summary-smoke-user", email="summary-smoke@example.com", password_hash=auth.hash_password("summary-password"))
    billing_store.create_purchase(purchase_id="summary-smoke-purchase", user_id="summary-smoke-user", plan="pro", amount=4900, currency="cny", checkout_attempt_id="summary-smoke-attempt", idempotency_key="summary-smoke-idem")
    billing_store.fulfill_purchase("summary-smoke-purchase", session_id="summary-smoke-session", payment_intent_id="summary-smoke-payment")
    token, _ = auth.create_session("summary-smoke-user")
    TEST_REQUEST = FakeRequest(token)

    server = HTTPServer(("127.0.0.1", 0), _LLMHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    original_base = settings.llm_base_url
    original_key = settings.dashscope_api_key
    original_extract = ytdlp_service.extract_best_subtitle

    settings.llm_base_url = f"http://127.0.0.1:{server.server_port}/v1"
    settings.dashscope_api_key = "sk-test-key"
    ytdlp_service.extract_best_subtitle = lambda *a, **k: make_fake_subtitle()

    jobs_module.registry.startup()
    try:
        test_happy_path()
        test_markdown_export()
        test_result_reload_from_disk()
        test_auto_subtitle_fallback()
        test_failure_paths()
        test_cancel()
        test_delete_and_reload()
        test_registry_isolated_for_summaries()
    finally:
        jobs_module.registry.shutdown()
        settings.llm_base_url = original_base
        settings.dashscope_api_key = original_key
        ytdlp_service.extract_best_subtitle = original_extract
        server.shutdown()
        settings.database_path = old_database
        shutil.rmtree(temp_database_dir, ignore_errors=True)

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