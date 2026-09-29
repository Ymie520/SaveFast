"""VidGrab 后端无额外依赖回归测试。

用法：
    .venv/Scripts/python.exe scripts/regression_test.py

该脚本不下载真实视频，覆盖容易回归的解析超时、任务删除竞态、健康状态
和链接校验。真实解析链路可在后端启动后用 curl 或浏览器手动验证。
"""

from __future__ import annotations

import asyncio
import shutil
import sys
import tempfile
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import HTTPException
from pydantic import ValidationError

from backend import ytdlp_service
from backend.config import settings
from backend.jobs import JobRegistry
from backend.main import health
from backend.models import JobMode, ParseRequest, SubtitleRequest
from backend.routers import parse as parse_router


async def test_parse_timeout() -> None:
    """解析超时返回 504，且不会同步阻塞调用方。"""
    original_probe = parse_router.probe
    original_timeout = settings.parse_timeout

    def slow_probe(_url: str):
        time.sleep(1.25)
        raise AssertionError("后台解析线程不应影响超时响应")

    parse_router.probe = slow_probe
    settings.parse_timeout = 1
    started = time.perf_counter()
    try:
        try:
            await parse_router.parse_video(ParseRequest(url="https://example.com/video"))
        except HTTPException as exc:
            assert exc.status_code == 504, exc.detail
            assert "超时" in exc.detail
        else:
            raise AssertionError("预期解析超时")
        assert time.perf_counter() - started < 1.18
    finally:
        parse_router.probe = original_probe
        settings.parse_timeout = original_timeout


def test_delete_race() -> None:
    """删除进行中任务后，worker 不应重新写回任务目录。"""
    original_download = ytdlp_service.download
    original_download_dir = settings.download_dir
    temp_dir = Path(tempfile.mkdtemp(prefix="vidgrab-test-"))
    settings.download_dir = temp_dir
    registry = JobRegistry()

    def fake_download(url, format_id, out_dir, *, cancel_event, on_progress, title_hint=None):
        out_dir.mkdir(parents=True, exist_ok=True)
        for _ in range(50):
            if cancel_event.is_set():
                raise ytdlp_service.DownloadCancelled("测试取消")
            time.sleep(0.01)
        path = out_dir / "result.mp4"
        path.write_bytes(b"test")
        return ytdlp_service.DownloadResult(str(path), 4, "test")

    ytdlp_service.download = fake_download
    try:
        registry.startup()
        job = registry.create("https://example.com/video", "__best__", JobMode.CENTER)
        time.sleep(0.04)
        assert registry.delete(job.id)
        time.sleep(0.35)
        assert registry.get(job.id) is None
        assert not job.output_dir.exists()
    finally:
        registry.shutdown()
        ytdlp_service.download = original_download
        settings.download_dir = original_download_dir
        shutil.rmtree(temp_dir, ignore_errors=True)


async def main() -> None:
    await test_parse_timeout()
    test_delete_race()

    health_response = await health()
    assert health_response.available, health_response

    try:
        ParseRequest(url="not-a-url")
    except ValidationError as exc:
        assert "http://" in str(exc)
    else:
        raise AssertionError("预期 URL 校验失败")

    subtitle = SubtitleRequest(
        url="https://example.com/video",
        language="zh-Hans",
        is_auto=True,
        format="SRT",
    )
    assert subtitle.format == "srt"
    try:
        SubtitleRequest(url="https://example.com/video", format="txt")
    except ValidationError as exc:
        assert "vtt" in str(exc)
    else:
        raise AssertionError("预期字幕格式校验失败")

    print("回归测试通过：解析超时、删除竞态、健康状态、链接校验、字幕参数")


if __name__ == "__main__":
    asyncio.run(main())
