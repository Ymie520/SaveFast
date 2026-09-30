"""B站字幕接口适配器的离线回归测试。

运行：.venv\\Scripts\\python.exe scripts/bilibili_subtitles_test.py

本脚本不启动服务、不读取项目 `.env`，也不访问真实网络。导入后端模块前先
注入最小测试配置，并用假 Session/Response 覆盖 `curl_cffi` 的请求入口。
测试依据：`docs/开发文档.md` 第四部分第 20 条的 B站字幕链路与安全边界。
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# `backend.config` 默认会在导入时读取项目 `.env`。这个测试只需要少量配置，
# 直接提供一个内存模块，避免测试接触任何本机环境变量或密钥文件。
_TEST_ROOT = Path(tempfile.mkdtemp(prefix="vidgrab-bilibili-test-"))
_TEST_DOWNLOAD_DIR = _TEST_ROOT / "downloads"
_TEST_SUMMARIES_DIR = _TEST_ROOT / "summaries"
_TEST_DOWNLOAD_DIR.mkdir()
_TEST_SUMMARIES_DIR.mkdir()

_fake_config = types.ModuleType("backend.config")
_fake_config.settings = types.SimpleNamespace(
    bilibili_cookie="SESSDATA=test-cookie",
    download_dir=_TEST_DOWNLOAD_DIR,
    summaries_dir=_TEST_SUMMARIES_DIR,
    max_concurrent_downloads=1,
    summary_max_chars=60000,
    job_ttl_hours=24,
)
sys.modules["backend.config"] = _fake_config

from backend import bilibili_subtitles  # noqa: E402
from backend.jobs import Job  # noqa: E402
from backend.models import JobKind, JobMode  # noqa: E402
from backend.subtitle_parser import Cue  # noqa: E402


BVID = "BV1Q541167Qg"
VIDEO_URL = f"https://www.bilibili.com/video/{BVID}/?p=2"
SUBTITLE_URL = "https://aisubtitle.hdslb.com/bfs/subtitle/ai.json"


class FakeResponse:
    """只实现字幕适配器用到的响应接口。"""

    def __init__(
        self,
        status_code: int = 200,
        *,
        payload: object | None = None,
        body: bytes | None = None,
        chunks: list[bytes] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self.headers = headers or {}
        if body is not None:
            self._chunks = [body]
        elif chunks is not None:
            self._chunks = chunks
        else:
            self._chunks = [json.dumps(payload, ensure_ascii=False).encode("utf-8")]
        self.closed = False

    def iter_content(self, _chunk_size: int):
        return iter(self._chunks)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise AssertionError(f"测试响应不应调用 raise_for_status：HTTP {self.status_code}")

    def close(self) -> None:
        self.closed = True


class FakeSession:
    """记录请求，并按顺序返回预置响应，绝不会访问网络。"""

    def __init__(self, responses: list[FakeResponse], headers: dict[str, str] | None = None) -> None:
        self.responses = list(responses)
        self.headers = dict(headers or {})
        self.calls: list[dict[str, object]] = []

    def __enter__(self) -> "FakeSession":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def get(self, url: str, **kwargs: object) -> FakeResponse:
        self.calls.append({"url": url, "kwargs": kwargs})
        if not self.responses:
            raise AssertionError(f"测试请求超出预置响应数量：{url}")
        return self.responses.pop(0)


class BilibiliSubtitleTests(unittest.TestCase):
    """覆盖公开字幕接口的安全边界与格式转换。"""

    def session_patch(self, responses: list[FakeResponse]):
        """把适配器中的 Session 替换成假会话，并返回会话实例。"""
        session = FakeSession(responses)
        replacement = patch.object(
            bilibili_subtitles.curl_requests,
            "Session",
            side_effect=lambda headers=None, **_kwargs: self._remember_session(
                session, headers
            ),
        )
        return replacement, session

    @staticmethod
    def _remember_session(session: FakeSession, headers: dict[str, str] | None) -> FakeSession:
        session.headers = dict(headers or {})
        return session

    def test_host_trust_and_platform_detection(self) -> None:
        """平台识别与字幕 CDN 信任规则不能被相似域名绕过。"""
        accepted_platform_urls = [
            "https://bilibili.com/video/1",
            "http://www.bilibili.com/video/1",
            "https://sub.bilibili.com/video/1",
            "https://b23.tv/abc",
        ]
        for url in accepted_platform_urls:
            with self.subTest(url=url):
                self.assertTrue(bilibili_subtitles.is_bilibili_url(url))

        rejected_platform_urls = [
            "https://bilibili.com.evil.example/video/1",
            "https://notbilibili.com/video/1",
            "https://b23.tv.evil.example/abc",
            "https://example.com/video/1",
        ]
        for url in rejected_platform_urls:
            with self.subTest(url=url):
                self.assertFalse(bilibili_subtitles.is_bilibili_url(url))

        trusted_subtitle_urls = [
            "https://hdslb.com/subtitle.json",
            "https://aisubtitle.hdslb.com/subtitle.json",
            "https://bilibili.com/subtitle.json",
            "https://www.bilibili.com:443/subtitle.json",
            "HTTPS://AISUBTITLE.HDSLB.COM/subtitle.json",
            "https://hdslb.com./subtitle.json",
        ]
        for url in trusted_subtitle_urls:
            with self.subTest(url=url):
                self.assertTrue(bilibili_subtitles._trusted_subtitle_url(url))

        untrusted_subtitle_urls = [
            "http://hdslb.com/subtitle.json",
            "https://hdslb.com:444/subtitle.json",
            "https://evilhdslb.com/subtitle.json",
            "https://hdslb.com.evil.example/subtitle.json",
            "https://user:password@hdslb.com/subtitle.json",
            # 服务端下发恶意或损坏端口时，信任判断应返回 False，而不是让异常冒出。
            "https://hdslb.com:not-a-port/subtitle.json",
        ]
        for url in untrusted_subtitle_urls:
            with self.subTest(url=url):
                try:
                    trusted = bilibili_subtitles._trusted_subtitle_url(url)
                except ValueError as exc:
                    self.fail(f"不可信字幕地址应安全返回 False，不应抛出 ValueError：{url}：{exc}")
                self.assertFalse(trusted)

    def test_list_tracks_uses_requested_page_and_parses_ai_zh(self) -> None:
        """view -> dm/view 必须选中当前分P，并把 ai-zh 标为自动字幕。"""
        view_payload = {
            "code": 0,
            "data": {
                "aid": 9001,
                "title": "测试分P视频",
                "pages": [
                    {"cid": 101, "page": 1},
                    {"cid": 202, "page": 2},
                ],
            },
        }
        dm_payload = {
            "code": 0,
            "data": {
                "subtitle": {
                    "subtitles": [
                        {
                            "lan": "ai-zh",
                            "lan_doc": "中文（自动生成）",
                            "ai_type": 1,
                            "subtitle_url": "//aisubtitle.hdslb.com/bfs/subtitle/ai.json",
                        },
                        {
                            "lan": "en",
                            "lan_doc": "English",
                            "subtitle_url": "http://sub.bilibili.com/bfs/subtitle/en.json",
                        },
                        {
                            "lan": "bad",
                            "subtitle_url": "https://evil.example/subtitle.json",
                        },
                        {
                            "lan": "lookalike",
                            "subtitle_url": "https://hdslb.com.evil.example/subtitle.json",
                        },
                        {"lan": "missing-url"},
                        {"subtitle_url": "https://hdslb.com/no-language.json"},
                    ]
                }
            },
        }
        replacement, session = self.session_patch(
            [FakeResponse(payload=view_payload), FakeResponse(payload=dm_payload)]
        )
        with replacement:
            tracks = bilibili_subtitles.list_tracks(VIDEO_URL)

        self.assertEqual(len(tracks), 2)
        auto_track, manual_track = tracks
        self.assertEqual(auto_track.language, "ai-zh")
        self.assertEqual(auto_track.name, "中文（自动生成）")
        self.assertTrue(auto_track.is_auto)
        self.assertEqual(auto_track.url, SUBTITLE_URL)
        self.assertEqual(auto_track.title, "测试分P视频")
        self.assertEqual(manual_track.language, "en")
        self.assertFalse(manual_track.is_auto)
        self.assertEqual(
            manual_track.url,
            "https://sub.bilibili.com/bfs/subtitle/en.json",
        )

        self.assertEqual(len(session.calls), 2)
        self.assertEqual(
            session.calls[0]["url"],
            "https://api.bilibili.com/x/web-interface/view",
        )
        self.assertEqual(session.calls[0]["kwargs"], {
            "params": {"bvid": BVID},
            "allow_redirects": False,
            "timeout": 20,
            "stream": True,
            "impersonate": "chrome",
        })
        self.assertEqual(
            session.calls[1]["url"],
            "https://api.bilibili.com/x/v2/dm/view",
        )
        self.assertEqual(session.calls[1]["kwargs"]["params"], {
            "aid": 9001,
            "oid": 202,
            "type": 1,
        })
        self.assertEqual(
            session.headers["Referer"],
            f"https://www.bilibili.com/video/{BVID}/",
        )
        self.assertEqual(session.headers["Cookie"], "SESSDATA=test-cookie")

    def test_page_validation_and_out_of_range_page(self) -> None:
        """分P编号必须是正整数，且不能超过视频实际分P数量。"""
        for suffix in ("?p=0", "?p=-1", "?p=abc", "?p=10001"):
            with self.subTest(suffix=suffix):
                with self.assertRaisesRegex(
                    bilibili_subtitles.BilibiliSubtitleError,
                    "分 P 编号不正确",
                ):
                    bilibili_subtitles.list_tracks(
                        f"https://www.bilibili.com/video/{BVID}/{suffix}"
                    )

        view_payload = {
            "code": 0,
            "data": {
                "aid": 9001,
                "title": "测试分P视频",
                "pages": [{"cid": 101}],
            },
        }
        replacement, session = self.session_patch([FakeResponse(payload=view_payload)])
        with replacement:
            with self.assertRaisesRegex(
                bilibili_subtitles.BilibiliSubtitleError,
                "没有指定的分 P",
            ):
                bilibili_subtitles.list_tracks(
                    f"https://www.bilibili.com/video/{BVID}/?p=2"
                )
        self.assertEqual(len(session.calls), 1)

    def test_fetch_subtitle_filters_invalid_cues_and_sorts(self) -> None:
        """空正文、非法时间段都不能伪装成有效字幕，合法段按起点排序。"""
        payload = {
            "code": 0,
            "body": [
                {"content": "  第二句  ", "from": 2.5, "to": 3.5},
                {"content": "", "from": 0, "to": 1},
                {"content": "   ", "from": 0, "to": 1},
                {"content": "负数", "from": -1, "to": 1},
                {"content": "倒序", "from": 4, "to": 3},
                {"content": "超过时长", "from": 1, "to": 86400.1},
                {"content": "非数字", "from": "bad", "to": 1},
                {"content": "第一句", "from": 0.5, "to": 1.25},
                {"content": "NaN", "from": "nan", "to": 2},
                {"content": "Infinity", "from": "inf", "to": 2},
                {"content": "缺字段", "from": 5},
                "不是对象",
            ],
        }
        track = bilibili_subtitles.BilibiliTrack(
            language="ai-zh",
            name="中文（自动生成）",
            is_auto=True,
            url=SUBTITLE_URL,
            title="测试视频",
        )
        response = FakeResponse(payload=payload)
        replacement, session = self.session_patch([response])
        with replacement:
            subtitle = bilibili_subtitles.fetch_subtitle(track, VIDEO_URL)

        self.assertEqual([cue.text for cue in subtitle.cues], ["第一句", "第二句"])
        self.assertEqual([(cue.start, cue.end) for cue in subtitle.cues], [
            (0.5, 1.25),
            (2.5, 3.5),
        ])
        self.assertIs(subtitle.track, track)
        self.assertNotIn("Cookie", session.headers)
        self.assertEqual(session.headers["Referer"], VIDEO_URL)
        self.assertTrue(response.closed)

    def test_fetch_subtitle_rejects_empty_or_malformed_body(self) -> None:
        """正文不是列表或过滤后为空时必须明确失败。"""
        track = bilibili_subtitles.BilibiliTrack(
            language="ai-zh",
            name="中文（自动生成）",
            is_auto=True,
            url=SUBTITLE_URL,
        )
        cases = [
            ({"code": 0, "body": []}, "正文为空"),
            ({"code": 0, "body": [{"content": "", "from": 0, "to": 1}]}, "正文为空"),
            ({"code": 0, "body": {}}, "正文格式不正确"),
            ({"code": 0}, "正文格式不正确"),
        ]
        for payload, message in cases:
            with self.subTest(message=message, payload=payload):
                response = FakeResponse(payload=payload)
                replacement, _session = self.session_patch([response])
                with replacement:
                    with self.assertRaisesRegex(
                        bilibili_subtitles.BilibiliSubtitleError,
                        message,
                    ):
                        bilibili_subtitles.fetch_subtitle(track, VIDEO_URL)
                self.assertTrue(response.closed)

    def test_redirects_are_checked_each_time(self) -> None:
        """视频接口拒绝重定向，字幕接口只允许继续留在可信域名。"""
        api_redirect_response = FakeResponse(
            302,
            headers={"location": "https://api.bilibili.com/other"},
        )
        api_client = FakeSession([api_redirect_response])
        with self.assertRaisesRegex(
            bilibili_subtitles.BilibiliSubtitleError,
            "视频接口发生意外重定向",
        ):
            bilibili_subtitles._request_json(
                api_client,
                "https://api.bilibili.com/x/web-interface/view",
            )
        self.assertTrue(api_redirect_response.closed)

        external_redirect_response = FakeResponse(
            302,
            headers={"location": "https://evil.example/subtitle.json"},
        )
        external_client = FakeSession([external_redirect_response])
        with self.assertRaisesRegex(
            bilibili_subtitles.BilibiliSubtitleError,
            "重定向到非 B站 域名",
        ):
            bilibili_subtitles._request_json(
                external_client,
                SUBTITLE_URL,
                subtitle=True,
            )
        self.assertTrue(external_redirect_response.closed)
        self.assertEqual(len(external_client.calls), 1)

        final_payload = {"code": 0, "data": {"ok": True}}
        first_redirect = FakeResponse(302, headers={"location": "/signed-final.json"})
        final_response = FakeResponse(payload=final_payload)
        trusted_client = FakeSession([first_redirect, final_response])
        result = bilibili_subtitles._request_json(
            trusted_client,
            SUBTITLE_URL,
            subtitle=True,
        )
        self.assertEqual(result, final_payload)
        self.assertTrue(first_redirect.closed)
        self.assertTrue(final_response.closed)
        self.assertEqual(trusted_client.calls[1]["url"], "https://aisubtitle.hdslb.com/signed-final.json")
        self.assertIsNone(trusted_client.calls[1]["kwargs"]["params"])

        loop_responses = [
            FakeResponse(302, headers={"location": f"/redirect-{index}.json"})
            for index in range(3)
        ]
        loop_client = FakeSession(loop_responses)
        with self.assertRaisesRegex(
            bilibili_subtitles.BilibiliSubtitleError,
            "重定向次数过多",
        ):
            bilibili_subtitles._request_json(
                loop_client,
                SUBTITLE_URL,
                subtitle=True,
            )
        self.assertTrue(all(response.closed for response in loop_responses))

    def test_response_size_limit_and_untrusted_initial_url(self) -> None:
        """字幕响应超过上限或初始地址不可信时必须在解析前拒绝。"""
        oversized = FakeResponse(
            chunks=[b"x" * (bilibili_subtitles._MAX_JSON_BYTES + 1)]
        )
        oversized_client = FakeSession([oversized])
        with self.assertRaisesRegex(
            bilibili_subtitles.BilibiliSubtitleError,
            "内容过大",
        ):
            bilibili_subtitles._request_json(
                oversized_client,
                SUBTITLE_URL,
                subtitle=True,
            )
        self.assertTrue(oversized.closed)

        untrusted_client = FakeSession([])
        with self.assertRaisesRegex(
            bilibili_subtitles.BilibiliSubtitleError,
            "不是可信的 B站 域名",
        ):
            bilibili_subtitles._request_json(
                untrusted_client,
                "https://evil.example/subtitle.json",
                subtitle=True,
            )
        self.assertEqual(untrusted_client.calls, [])

    def test_format_cues_vtt_and_srt(self) -> None:
        """VTT/SRT 使用同一组时间段，毫秒进位和小时格式都要稳定。"""
        cues = [
            Cue(start=0.001, end=1.2346, text="第一句"),
            Cue(start=3661.9996, end=3662.5, text="第二句"),
        ]
        expected_vtt = (
            "WEBVTT\n\n"
            "00:00:00.001 --> 00:00:01.235\n"
            "第一句\n\n"
            "01:01:02.000 --> 01:01:02.500\n"
            "第二句\n"
        )
        expected_srt = (
            "1\n"
            "00:00:00,001 --> 00:00:01,235\n"
            "第一句\n\n"
            "2\n"
            "01:01:02,000 --> 01:01:02,500\n"
            "第二句\n"
        )
        self.assertEqual(bilibili_subtitles.format_cues(cues, "vtt"), expected_vtt)
        self.assertEqual(bilibili_subtitles.format_cues(cues, "srt"), expected_srt)
        self.assertEqual(bilibili_subtitles.format_cues([], "vtt"), "WEBVTT\n")
        self.assertEqual(bilibili_subtitles.format_cues([], "srt"), "\n")
        with self.assertRaisesRegex(ValueError, "只支持 vtt 或 srt"):
            bilibili_subtitles.format_cues(cues, "ass")

    def test_job_json_round_trip_keeps_summary_request(self) -> None:
        """总结任务重启恢复后仍须保留原始字幕选择与视频元数据。"""
        summary_request = {
            "language": "ai-zh",
            "is_auto": True,
            "duration": 321,
            "uploader": "测试作者",
            "webpage_url": VIDEO_URL,
            "nested": {"source": "dm/view"},
        }
        job = Job(
            "summary-test-id",
            VIDEO_URL,
            None,
            JobMode.CENTER,
            title="测试视频",
            platform="bilibili",
            kind=JobKind.SUMMARY,
            summary_request=summary_request,
        )
        payload = job.to_json()
        self.assertEqual(payload["summary_request"], summary_request)

        restored = Job.from_json(payload)
        self.assertIs(restored.kind, JobKind.SUMMARY)
        self.assertEqual(restored.summary_request, summary_request)
        self.assertEqual(restored.subtitle_language, job.subtitle_language)
        self.assertEqual(restored.url, VIDEO_URL)

        download_job = Job(
            "download-test-id",
            VIDEO_URL,
            "18",
            JobMode.CENTER,
            kind=JobKind.DOWNLOAD,
            summary_request=summary_request,
        )
        self.assertNotIn("summary_request", download_job.to_json())


if __name__ == "__main__":
    try:
        unittest.main(verbosity=2)
    finally:
        shutil.rmtree(_TEST_ROOT, ignore_errors=True)
