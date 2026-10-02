"""SaveFast 后端无额外依赖回归测试。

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

from backend import auth, database
from backend import ytdlp_service
from backend.config import settings
from backend.jobs import JobRegistry
from backend.main import health
from backend.models import JobMode, ParseRequest, SubtitleRequest
from backend.routers import parse as parse_router


class FakeRequest:
    def __init__(self, token: str) -> None:
        self.cookies = {settings.session_cookie_name: token}
        self.client = type("Client", (), {"host": "127.0.0.1"})()


TEST_REQUEST: FakeRequest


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
            await parse_router.parse_video(ParseRequest(url="https://example.com/video"), TEST_REQUEST)
        except HTTPException as exc:
            assert exc.status_code == 504, exc.detail
            assert "超时" in exc.detail
        else:
            raise AssertionError("预期解析超时")
        assert time.perf_counter() - started < 1.18
    finally:
        parse_router.probe = original_probe
        settings.parse_timeout = original_timeout


def test_youtube_uses_common_ytdlp_path() -> None:
    """YouTube 应走通用 yt-dlp 解析路径，而不是停用或 Provider 分支。"""
    original_extract_info = ytdlp_service.YoutubeDL.extract_info
    captured: dict = {}

    def fake_extract_info(self, url, download=False):
        captured["url"] = url
        captured["download"] = download
        captured["opts"] = dict(self.params)
        return {
            "id": "youtube-test",
            "title": "测试视频",
            "duration": 12,
            "extractor_key": "Youtube",
            "webpage_url": url,
            "formats": [
                {"format_id": "18", "ext": "mp4", "height": 360, "width": 640, "vcodec": "avc1", "acodec": "mp4a"},
            ],
            "subtitles": {},
            "automatic_captions": {},
        }

    ytdlp_service.YoutubeDL.extract_info = fake_extract_info
    try:
        result = ytdlp_service.probe("https://www.youtube.com/watch?v=test")
        assert result.platform == "Youtube"
        assert captured["download"] is False
        assert captured["opts"].get("noplaylist") is True
        assert "extractor_args" not in captured["opts"]
    finally:
        ytdlp_service.YoutubeDL.extract_info = original_extract_info


def test_youtube_cached_subtitle_reuse() -> None:
    """解析后紧接总结时应复用字幕 URL，避免再次触发 YouTube 提取器限流。"""
    original_extract_info = ytdlp_service.YoutubeDL.extract_info
    original_urlopen = ytdlp_service.urlopen
    ytdlp_service._youtube_info_cache.clear()
    calls = {"extract": 0}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _limit=-1):
            return b"WEBVTT\\n\\n00:00:00.000 --> 00:00:01.000\\nhello\\n"

    def fake_extract_info(self, url, download=False):
        calls["extract"] += 1
        return {
            "id": "youtube-test",
            "title": "测试视频",
            "duration": 12,
            "extractor_key": "Youtube",
            "webpage_url": url,
            "formats": [
                {"format_id": "18", "ext": "mp4", "height": 360, "width": 640, "vcodec": "avc1", "acodec": "mp4a"},
            ],
            "subtitles": {"en": [{"ext": "vtt", "url": "https://subtitle.example.test/en.vtt"}]},
            "automatic_captions": {},
        }

    ytdlp_service.YoutubeDL.extract_info = fake_extract_info
    ytdlp_service.urlopen = lambda request, timeout=30: FakeResponse()
    try:
        url = "https://www.youtube.com/watch?v=cached-test"
        ytdlp_service.probe(url)
        result = ytdlp_service.extract_subtitle(url, "en", False, "vtt")
        assert result.content.startswith("WEBVTT")
        assert calls["extract"] == 1, "字幕读取不应再次调用 yt-dlp 提取器"
    finally:
        ytdlp_service.YoutubeDL.extract_info = original_extract_info
        ytdlp_service.urlopen = original_urlopen
        ytdlp_service._youtube_info_cache.clear()


def test_delete_race() -> None:
    """删除进行中任务后，worker 不应重新写回任务目录。"""
    original_download = ytdlp_service.download
    original_download_dir = settings.download_dir
    temp_dir = Path(tempfile.mkdtemp(prefix="vidgrab-test-"))
    settings.download_dir = temp_dir
    registry = JobRegistry()

    def fake_download(
        url,
        format_id,
        out_dir,
        *,
        cancel_event,
        on_progress,
        title_hint=None,
        subtitle_language=None,
        subtitle_is_auto=False,
    ):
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


def test_subtitle_file_pick() -> None:
    """取字幕时必须按实际落盘后缀匹配。

    回归点：B站 的字幕轨道只有 srt，yt-dlp 会在 `subtitlesformat="vtt"` 时
    降级写出 `.srt` 文件（`_write_subtitles` 用字幕项自身的 ext 拼文件名）。
    早先的实现按「请求的格式」筛文件，一个都找不到，把「已取到字幕」
    误判成「平台未返回字幕正文」。
    """
    from backend.ytdlp_service import _pick_subtitle_file

    temp_dir = Path(tempfile.mkdtemp(prefix="vidgrab-subs-"))
    try:
        # 空目录：没有任何字幕文件
        assert _pick_subtitle_file(temp_dir) is None, "空目录应返回 None"

        # 只请求了 vtt，但平台只有 srt —— 这正是 B站 的情形
        srt = temp_dir / "BV1xx.zh-Hans.srt"
        srt.write_text(
            "1\n00:00:01,000 --> 00:00:03,000\n你好，世界\n\n",
            encoding="utf-8",
        )
        assert _pick_subtitle_file(temp_dir) == srt, "应识别出 srt 字幕文件"

        # 同时存在两种格式时取体积最大的那个（正片字幕通常更完整）
        vtt = temp_dir / "BV1xx.en.vtt"
        vtt.write_text("WEBVTT\n\n00:00.000 --> 00:01.000\nhi\n\n", encoding="utf-8")
        assert _pick_subtitle_file(temp_dir) == srt, "体积更大的 srt 应优先"

        # 其它后缀不该被误认成字幕
        (temp_dir / "BV1xx.mp4").write_bytes(b"x" * 9999)
        assert _pick_subtitle_file(temp_dir) == srt, "视频文件不应被当成字幕"

        # 解析出来的正文要能被 subtitle_parser 正常读回（srt 的时间码是逗号分隔）
        from backend.subtitle_parser import build_segments, parse_subtitle

        cues = parse_subtitle(srt.read_text(encoding="utf-8"))
        assert len(cues) == 1 and cues[0].text == "你好，世界", cues
        assert len(build_segments(cues)) == 1
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


async def main() -> None:
    global TEST_REQUEST
    old_database = settings.database_path
    temp_database_dir = Path(tempfile.mkdtemp(prefix="savefast-regression-test-"))
    settings.database_path = temp_database_dir / "regression.sqlite3"
    database.init_db()
    database.create_user(user_id="regression-user", email="regression@example.com", password_hash=auth.hash_password("password"))
    token, _ = auth.create_session("regression-user")
    TEST_REQUEST = FakeRequest(token)
    test_youtube_uses_common_ytdlp_path()
    test_youtube_cached_subtitle_reuse()
    await test_parse_timeout()
    test_delete_race()
    test_subtitle_file_pick()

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

    print("回归测试通过：YouTube 通用解析、解析超时、删除竞态、字幕文件识别、健康状态、链接校验、字幕参数")
    settings.database_path = old_database
    shutil.rmtree(temp_database_dir, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
