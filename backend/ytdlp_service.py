"""yt-dlp 薄封装：链接解析与视频下载。

设计原则（详见 `README.md`）
-----------------------------------
1. **不修改 yt-dlp 源码**，只通过 `ydl_opts` 字典定制，保持可跟随上游升级。
2. **每个任务创建独立的 YoutubeDL 实例**，因为实例内部持有可变状态
   （`_progress_hooks`、`params` 等），多线程共享会导致进度回调串台。
3. **协式取消**：通过 progress_hook 检查取消标志并抛 DownloadCancelled，
   不用强杀线程，避免留下损坏的半成品文件。

文件名策略（重要）
-----------------
不使用 `restrictfilenames=True`：它会把中文标题整个过滤掉，
例如 "【中文标题】这是一个测试视频" 会变成单个 "_"。
实测见 `README.md`中的相关约束 13 条。

改用 yt-dlp 默认清洗（restricted=False）：保留中文，把 Windows 非法字符
替换为全角等价字符（`:` → `：`、`/` → `⧸` 等），结果在所有平台均合法。
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadCancelled, DownloadError, ExtractorError, sanitize_filename

from . import bilibili_subtitles, douyin_browser
# 直链档位前缀对路由层可见：创建任务时要据此校验（并限制目标域名）
from .douyin_browser import DOUYIN_DIRECT_PREFIX
from .ffmpeg_env import ffmpeg_location, resolve_ffmpeg
from .config import settings
from .models import FormatKind, FormatOption, ParseResponse, SubtitleOption
from .subtitle_parser import parse_subtitle

logger = logging.getLogger(__name__)

# 特殊 format_id 令牌，由本模块解释，不是 yt-dlp 的原生格式 id
FORMAT_BEST = "__best__"
FORMAT_AUDIO_MP3 = "__audio_mp3__"
FORMAT_AUDIO_M4A = "__audio_m4a__"

# 临时文件后缀，用于识别未完成的文件
_TEMP_SUFFIXES = (".part", ".ytdl", ".temp", ".tmp")

# 字幕文件后缀。产品语义是「字幕内嵌进视频」，这些文件只是 yt-dlp 内嵌前的
# 中间产物，既不能算最终产物（否则会被当成「体积最大的正片」的竞争者），
# 也不能在取消后残留。
_SUBTITLE_SUFFIXES = (".vtt", ".srt", ".ass", ".lrc")

# `extract_subtitle` 真正能读回来的字幕后缀。
#
# 为什么不是只认调用方请求的那一种：**落盘后缀由字幕项自身的 ext 决定，
# `subtitlesformat` 只是一个偏好**（见 yt-dlp 的 `_write_subtitles()`，
# 它用 `sub_info['ext']` 拼文件名；`process_subtitles()` 在偏好里找不到匹配时
# 会降级用 `formats[-1]`，只给一条 warning，不会失败）。
# B站 的字幕轨道只有 srt 这一种格式，所以请求 vtt 时实际写出的是 `.srt` 文件——
# 只按请求格式收集会一个文件都找不到，把「取到了字幕」误判成
# 「平台未返回字幕正文」（实测确认）。
_READABLE_SUBTITLE_SUFFIXES = (".vtt", ".srt")

# 内嵌时统一索取 VTT：mp4 容器里 ffmpeg 会把文本字幕转成 mov_text，
# 而 ASS 这类带样式的字幕内嵌进 mp4 会丢样式（yt-dlp 源码里对此只给 warning）。
_EMBED_SUBTITLE_FORMAT = "vtt"

# YouTube 解析后短时间内复用已获取的字幕元数据，避免总结任务立即再次调用
# 提取器触发平台限流。缓存只存在内存中，不落盘、不跨进程共享。
_YOUTUBE_INFO_CACHE_TTL = 120.0
_youtube_info_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_youtube_info_cache_lock = threading.Lock()


def _is_youtube_url(url: str) -> bool:
    """识别 YouTube 链接，仅用于短期复用解析结果，不改变平台处理方式。"""
    host = (urlparse(url.strip()).hostname or '').lower().rstrip('.')
    return (
        host == 'youtube.com'
        or host.endswith('.youtube.com')
        or host == 'youtu.be'
        or host.endswith('.youtu.be')
        or host == 'youtube-nocookie.com'
        or host.endswith('.youtube-nocookie.com')
    )


def _remember_youtube_info(url: str, info: dict[str, Any]) -> None:
    if not _is_youtube_url(url):
        return
    with _youtube_info_cache_lock:
        _youtube_info_cache[url] = (time.monotonic(), info)


def _cached_youtube_info(url: str) -> Optional[dict[str, Any]]:
    if not _is_youtube_url(url):
        return None
    with _youtube_info_cache_lock:
        item = _youtube_info_cache.get(url)
        if item is None:
            return None
        created, info = item
        if time.monotonic() - created > _YOUTUBE_INFO_CACHE_TTL:
            _youtube_info_cache.pop(url, None)
            return None
        return info

# "标题 [BV1GJ411x7h7].f30016.mp4"，其中紧跟 [格式id] 之后的 ".f<格式ID>." 是识别特征。
# 严格锚定 "].f" 前缀而不是宽松的 ".f"，否则标题里恰好含 ".f"（如 "v1.final.mp4"）
# 的成品会被误删。
_STREAM_FRAGMENT_RE = re.compile(r"\]\.f[\w-]+\.\w+$")

# Windows 下路径总长限制约 260 字符（未启用长路径时）
_MAX_STEM_LENGTH = 100


class ParseError(Exception):
    """解析失败，携带面向用户的可读信息。"""

    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class DownloadFailed(Exception):
    """下载失败，携带面向用户的可读信息。"""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class SubtitleError(Exception):
    """字幕提取失败，携带面向用户的可读信息。"""

    def __init__(self, message: str, *, status_code: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class NoSubtitleError(SubtitleError):
    """平台确实没有可用的字幕轨道。

    与普通 SubtitleError 分开是有意的：只有「这个视频根本没有字幕」才是
    用户改不了的事实，提示应当落到平台上（B站 要配 Cookie、抖音基本没有
    字幕轨道），而网络抖动、限流或轨道下载失败属于可重试的偶发问题。
    """


@dataclass
class ProgressInfo:
    """归一化后的进度信息，供上层写入任务状态。"""

    # downloading     正在下载某一路流
    # stream_finished 某一路流刚下完，后续可能继续下载下一路，也可能进入后处理
    # postprocessing  已进入合并/转码等后处理阶段
    # finished        任务整体完成
    status: str
    downloaded_bytes: int = 0
    total_bytes: Optional[int] = None
    speed: Optional[float] = None
    eta: Optional[int] = None
    elapsed: Optional[float] = None
    filename: Optional[str] = None
    # 合并下载时会有多路流（视频流 + 音频流），进度会逐路从 0 到 100。
    # 用这两个字段告诉前端当前在第几路、处于哪个阶段，
    # 避免用户看到进度条"重置"而误以为出错。
    stream_index: int = 1
    phase: str = ""

    @property
    def progress(self) -> Optional[float]:
        """百分比。总量未知时返回 None，前端应显示不确定进度条。"""
        if not self.total_bytes or self.total_bytes <= 0:
            return None
        value = self.downloaded_bytes / self.total_bytes * 100
        return round(min(max(value, 0.0), 100.0), 2)


@dataclass
class DownloadResult:
    """下载完成后的结果。"""

    filepath: str
    filesize: int
    title: str
    thumbnail: Optional[str] = None
    platform: Optional[str] = None
    # 产物里是否真的带上了字幕轨。以 ffprobe 的实际探测结果为准，而不是
    # yt-dlp 的返回值——平台限流或需要登录态时字幕会静默失败，视频照常下完。
    subtitle_embedded: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class SubtitleResult:
    """下载后的字幕正文。"""

    title: str
    language: str
    is_auto: bool
    format: str
    content: str


def _normalize_url(url: str) -> str:
    """清理平台分享链接；保留原始视频页 URL，避免短链重定向丢失视频 ID。"""
    value = url.strip()
    parsed = urlparse(value)
    host = (parsed.hostname or '').lower()
    if host.endswith('douyin.com'):
        # v.douyin.com 短链必须由客户端跟随重定向；对已经是视频页的 URL
        # 只移除分享参数，避免签名参数干扰提取器。
        if host == 'v.douyin.com':
            try:
                request = Request(value, headers={'User-Agent': 'Mozilla/5.0'})
                with urlopen(request, timeout=10) as response:
                    redirected = response.geturl()
                if redirected and urlparse(redirected).path != '/':
                    value = redirected
                    parsed = urlparse(value)
            except Exception as exc:  # noqa: BLE001
                logger.info('抖音短链重定向失败，继续交给 yt-dlp 处理 url=%s reason=%s', value, exc)
        if '/video/' in parsed.path:
            return f'{parsed.scheme or "https"}://www.douyin.com{parsed.path}'
        # 推荐流 / 搜索页等弹窗式链接（`?modal_id=<id>`）yt-dlp 不识别，
        # 归一成标准详情页后再交给提取器；浏览器可用时通常不会走到这里。
        aweme_id = douyin_browser.extract_video_id(value)
        if aweme_id:
            return f'https://www.douyin.com/video/{aweme_id}'
    return value


def _cookie_opts(
    *,
    cookie_file: Optional[Path],
    cookie_header: Optional[str],
    cookie_browser: Optional[str],
) -> dict[str, Any]:
    """把 Cookie 的三级取值归一成 yt-dlp 选项。

    优先级为「文件 → 请求头 → 浏览器 Cookie」，只取第一个可用的。
    返回空字典表示没有配置任何 Cookie，此时 yt-dlp 走匿名请求。
    """
    if cookie_file and cookie_file.is_file():
        return {"cookiefile": str(cookie_file)}
    if cookie_header:
        return {"http_headers": {"Cookie": cookie_header}}
    if cookie_browser:
        return {"cookiesfrombrowser": (cookie_browser, None, None, None)}
    return {}


def _platform_opts(url: str) -> dict[str, Any]:
    """平台专用选项；Cookie 为可选配置，不影响其它站点。"""
    host = (urlparse(url).hostname or '').lower()

    if host.endswith('douyin.com') or host.endswith('iesdouyin.com'):
        opts: dict[str, Any] = {
            'http_headers': {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36',
                'Referer': 'https://www.douyin.com/',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            },
        }
        opts.update(_cookie_opts(
            cookie_file=settings.douyin_cookie_file,
            cookie_header=settings.douyin_cookie,
            cookie_browser=settings.douyin_cookie_browser,
        ))
        return opts

    if bilibili_subtitles.is_bilibili_url(url):
        # 原始链接携带分 P 参数；webpage_url 可能已被提取器清理。
        return _cookie_opts(
            cookie_file=settings.bilibili_cookie_file,
            cookie_header=settings.bilibili_cookie,
            cookie_browser=settings.bilibili_cookie_browser,
        )

    return {}


# --------------------------------------------------------------------------
# 选项构建
# --------------------------------------------------------------------------


def _base_opts(url: Optional[str] = None) -> dict[str, Any]:
    """所有场景共用的基础选项。"""
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,  # 我们自己用 hook 渲染进度
        "noplaylist": True,  # 明确只下单个视频，避免误下整个合集
        "ignoreerrors": False,
        # 网络健壮性
        "retries": 5,
        "fragment_retries": 5,
        "socket_timeout": 30,
        "nocheckcertificate": True,
        # 元数据提取
        "extract_flat": False,
        "no_color": True,
    }
    location = ffmpeg_location()
    if location:
        opts["ffmpeg_location"] = location
    if url:
        opts.update(_platform_opts(url))
    return opts


def _filename_opts(out_dir: Path) -> dict[str, Any]:
    """输出路径与文件名相关的选项。

    注意这里**不设置** restrictfilenames，保持 yt-dlp 默认行为以保留中文标题。
    """
    return {
        "paths": {"home": str(out_dir)},
        "outtmpl": {"default": f"%(title)s [%(id)s].%(ext)s"},
        # yt-dlp 在 Windows 上用的是全角字符替换策略，跨平台行为一致
        "windowsfilenames": True,
        # 限制文件名主体长度，规避 Windows 260 字符路径限制
        "trim_file_name": _MAX_STEM_LENGTH,
    }


# --------------------------------------------------------------------------
# 格式归并
# --------------------------------------------------------------------------

_QUALITY_HINTS: list[tuple[int, str]] = [
    (2160, "4K 超清"),
    (1440, "2K 超清"),
    (1080, "1080p 高清"),
    (720, "720p 标清"),
    (480, "480p 流畅"),
    (360, "360p 省流"),
]


def _quality_label(height: Optional[int], fallback: str) -> str:
    if height is None:
        return fallback
    for threshold, label in _QUALITY_HINTS:
        if height >= threshold:
            return label
    return f"{height}p"


def _has_codec(value: Optional[str]) -> bool:
    """yt-dlp 用 'none' 表示该流不含此类轨道。"""
    return bool(value) and value != "none"


def _pick_best_video(candidates: list[dict]) -> dict:
    """同一分辨率下挑选最佳视频格式。

    优先级：音视频合一 > 更大码率 > mp4 容器 > 更小体积
    """
    def sort_key(f: dict) -> tuple:
        has_audio = _has_codec(f.get("acodec"))
        tbr = f.get("tbr") or 0
        is_mp4 = 1 if f.get("ext") == "mp4" else 0
        # 查找时取最大，所以体积取负值让更小的排前面
        filesize = f.get("filesize") or f.get("filesize_approx") or 0
        return (has_audio, tbr, is_mp4, -filesize)

    return max(candidates, key=sort_key)


def consolidate_formats(info: dict[str, Any]) -> list[FormatOption]:
    """把 yt-dlp 冗长的 formats 列表归并成面向用户的清晰度档位。

    同一分辨率往往有十几种编码组合，直接暴露会造成选择困难。
    """
    raw_formats: list[dict] = info.get("formats") or []
    if not raw_formats:
        return []

    video_by_height: dict[int, list[dict]] = {}
    audio_only: list[dict] = []

    for f in raw_formats:
        has_video = _has_codec(f.get("vcodec"))
        has_audio = _has_codec(f.get("acodec"))
        if not has_video and not has_audio:
            continue  # 无效项，如纯 storyboard
        if has_video:
            height = f.get("height")
            if not height:
                # 抖音部分单文件流不会返回 height；保留为可下载的未知清晰度档位。
                height = 0
            video_by_height.setdefault(int(height), []).append(f)
        elif has_audio:
            audio_only.append(f)

    options: list[FormatOption] = []

    # 1. 最佳画质（自动挑选，省去用户思考）
    options.append(
        FormatOption(
            id=FORMAT_BEST,
            label="最佳画质（自动）",
            ext="mp4",
            resolution=None,
            height=None,
            filesize=None,
            has_video=True,
            has_audio=True,
            kind=FormatKind.VIDEO,
            note="自动选择平台支持的最高画质",
        )
    )

    # 2. 各分辨率档位，按高度降序
    for height in sorted(video_by_height, reverse=True):
        best = _pick_best_video(video_by_height[height])
        has_audio = _has_codec(best.get("acodec"))
        width = best.get("width")
        resolution = f"{width}x{height}" if width and height else (f"{height}p" if height else None)
        filesize = best.get("filesize") or best.get("filesize_approx")

        # 只有纯视频流时需要额外拉一条音轨再合并；抖音单文件流直接使用原始 ID。
        fmt_id = best["format_id"] if has_audio else f"{best['format_id']}+bestaudio/best"
        note = "" if has_audio else "需合并音视频"
        if not height:
            note = f"{note} · 平台未提供清晰度" if note else "平台未提供清晰度"

        options.append(
            FormatOption(
                id=fmt_id,
                label=_quality_label(height or None, "可用视频"),
                ext="mp4",
                resolution=resolution,
                height=height,
                filesize=filesize,
                has_video=True,
                has_audio=True,  # 合并后即有音频
                kind=FormatKind.VIDEO,
                note=note,
            )
        )

    # 3. 纯音频档位
    if audio_only:
        best_audio = max(
            audio_only,
            key=lambda f: (f.get("abr") or 0, f.get("filesize") or f.get("filesize_approx") or 0),
        )
        audio_size = best_audio.get("filesize") or best_audio.get("filesize_approx")
        abr = best_audio.get("abr")
        abr_note = f"{int(abr)}kbps 音质" if abr else "最佳音质"

        options.append(
            FormatOption(
                id=FORMAT_AUDIO_MP3,
                label="仅音频 MP3",
                ext="mp3",
                resolution=None,
                height=None,
                filesize=None,  # 转码后体积会变，无法准确预估
                has_video=False,
                has_audio=True,
                kind=FormatKind.AUDIO,
                note=f"{abr_note}，转码为 MP3",
            )
        )
        options.append(
            FormatOption(
                id=FORMAT_AUDIO_M4A,
                label="仅音频 M4A（原音质）",
                ext=best_audio.get("ext", "m4a"),
                resolution=None,
                height=None,
                filesize=audio_size,
                has_video=False,
                has_audio=True,
                kind=FormatKind.AUDIO,
                note=f"{abr_note}，不做转码",
            )
        )

    return options


# 本项目字幕链路真正能处理的格式。B站 会额外返回 danmaku（弹幕 XML）轨道，
# 它既不是字幕也无法被 extract_subtitle 处理，必须过滤掉，否则会在界面上
# 冒充「可用字幕」，点下去必然失败。
_SUBTITLE_FORMATS = frozenset({"vtt", "srt"})


def consolidate_subtitles(info: dict[str, Any]) -> list[SubtitleOption]:
    """归一化人工字幕和自动字幕的可用性信息。

    只保留可用格式中包含 vtt 或 srt 的轨道，据此排除弹幕等非字幕轨道。
    """
    options: list[SubtitleOption] = []
    for source_key, is_auto in (("subtitles", False), ("automatic_captions", True)):
        tracks = info.get(source_key) or {}
        if not isinstance(tracks, dict):
            continue
        for language, entries in sorted(tracks.items()):
            if not isinstance(entries, list):
                continue
            formats = sorted(
                {
                    str(entry.get("ext"))
                    for entry in entries
                    if isinstance(entry, dict) and entry.get("ext")
                }
            )
            if not formats:
                continue
            if not _SUBTITLE_FORMATS.intersection(formats):
                continue
            names = [
                str(entry.get("name"))
                for entry in entries
                if isinstance(entry, dict) and entry.get("name")
            ]
            options.append(
                SubtitleOption(
                    language=str(language),
                    name=names[0] if names else None,
                    is_auto=is_auto,
                    formats=formats,
                )
            )
    return options


# --------------------------------------------------------------------------
# 错误信息转换
# --------------------------------------------------------------------------

_ERROR_PATTERNS: list[tuple[str, str, int]] = [
    # 顺序重要：越具体的规则越要排在前面。
    # 限流要排在前面：取字幕（尤其是自动翻译轨道）比解析更容易触发平台限流，
    # 实测短时间内重复请求同一视频会拿到 429。原文是英文，直接透给用户看不懂。
    (
        r"too many requests|rate.?limit|\b429\b|请求过于频繁",
        "平台返回 429（请求过于频繁）：通常是短时间内重复请求触发的限流。请等待几分钟后重试，或换一条字幕轨道、换一个视频",
        429,
    ),
    # yt-dlp 对无法解析的视频统一说 "may be deleted or geo-restricted"，
    # 两种情况并存时不能只报其中一种，否则用户无法判断该换链接还是换网络。
    (
        r"may be deleted or geo.?restricted",
        "视频不存在、已被删除，或在当前地区不可用",
        404,
    ),
    (
        r"fresh cookies|fresh browser cookies|cookies.*needed",
        "抖音要求新鲜浏览器 Cookie。请先在 Chrome 打开该抖音视频并刷新，再重试；也可配置 VIDGRAB_DOUYIN_COOKIE_FILE",
        422,
    ),
    (r"not a bot|confirm you.{0,3}re not a bot|cookies-from-browser",
        "平台要求人机验证，需要在服务器配置 Cookie 后才能下载该站视频",
        422,
    ),
    (r"age.?restricted|age.?gate|confirm your age", "该视频有年龄限制，需要登录后才能访问", 422),
    (r"private video|video is private", "该视频已设为私有，无法访问", 422),
    (r"sign in|login required|requires authentication|请先登录", "该视频需要登录，暂不支持", 422),
    (r"members only|premium|会员专享|充电专属", "该视频为会员专享内容，暂不支持", 422),
    (r"not available in your country|geo.?restrict|地区", "该视频在当前地区不可用", 422),
    (r"video unavailable|removed|deleted|404|不存在|已删除", "视频不存在或已被删除", 404),
    (r"unsupported url", "暂不支持该网站，请确认链接是否正确", 400),
    (r"unable to extract|no video formats|未能解析", "未能解析出可用的视频格式", 422),
    (r"timed out|timeout|超时", "解析超时，请检查网络后重试", 504),
    (r"connection|network|ssl|certificate|网络", "网络连接失败，请检查网络或代理设置", 502),
]


def _humanize_error(raw: str) -> tuple[str, int]:
    """把 yt-dlp 的原始错误转成面向用户的中文提示。"""
    lowered = raw.lower()
    for pattern, message, status in _ERROR_PATTERNS:
        if re.search(pattern, lowered):
            return message, status

    # 去掉 yt-dlp 的 "ERROR: " 前缀与方括号标签，避免暴露内部细节
    cleaned = re.sub(r"^ERROR:\s*", "", raw.strip())
    cleaned = re.sub(r"\[[a-zA-Z_]+\]\s*", "", cleaned)
    cleaned = cleaned.split("\n")[0].strip()
    if len(cleaned) > 200:
        cleaned = cleaned[:200] + "…"
    return cleaned or "解析失败，请稍后重试", 400


# --------------------------------------------------------------------------
# 解析
# --------------------------------------------------------------------------


def probe(url: str) -> ParseResponse:
    """解析链接元数据，不触发下载。"""
    # 抖音：yt-dlp 依赖的 web 详情接口要求页面签名，纯 HTTP 客户端会被 WAF 拦成空响应。
    # 因此优先走真实浏览器适配器，失败时再退回 yt-dlp（给出统一的 Cookie 提示）。
    if douyin_browser.is_douyin_url(url) and douyin_browser.is_available():
        try:
            final_url, detail = douyin_browser.fetch_detail(url)
            logger.info("抖音解析使用浏览器适配器 url=%s", url)
            return douyin_browser.to_parse_response(url, final_url, detail)
        except douyin_browser.DouyinBrowserError as exc:
            logger.warning("抖音浏览器适配失败，回退 yt-dlp url=%s reason=%s", url, exc.message)

    url = _normalize_url(url)
    opts = _base_opts(url)
    # 解析阶段不需要 ffmpeg，也不需要写文件
    opts.update(
        {
            "skip_download": True,
            "writethumbnail": False,
            "extract_flat": False,
            # 让 yt-dlp 真正去探测字幕轨道。基类的 extract_subtitles() 只在
            # writesubtitles 或 listsubtitles 为真时才会调用 _get_subtitles()。
            #
            # 这里刻意**不用** listsubtitles：它会把 simulate 置为 list_only，
            # 并把整张字幕表打印到 stdout。writesubtitles 在 download=False
            # 时不会落任何文件，是这里需要的开关。
            "writesubtitles": True,
        }
    )

    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except DownloadCancelled:
        raise ParseError("解析已取消", status_code=499) from None
    except (DownloadError, ExtractorError) as exc:
        message, status = _humanize_error(str(exc))
        logger.warning("解析失败 url=%s reason=%s", url, exc)
        raise ParseError(message, status_code=status) from exc
    except Exception as exc:  # noqa: BLE001 - 兜底，避免 500 直接抛给用户
        logger.exception("解析时发生未预期错误 url=%s", url)
        raise ParseError(f"解析失败：{exc}", status_code=500) from exc

    if not info:
        raise ParseError("未能获取视频信息，请确认链接是否有效", status_code=422)

    # 播放列表/合集：取第一条，与 noplaylist 行为保持一致
    if info.get("_type") == "playlist":
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries:
            raise ParseError("该链接不包含可下载的视频", status_code=422)
        info = entries[0]

    _remember_youtube_info(url, info)
    title = info.get("title") or "未命名视频"
    formats = consolidate_formats(info)
    if not formats:
        raise ParseError("未能解析出可用的视频格式", status_code=422)

    subtitle_options = consolidate_subtitles(info)
    if bilibili_subtitles.is_bilibili_url(url):
        try:
            tracks = bilibili_subtitles.list_tracks(info.get("webpage_url") or url, info=info)
            if tracks:
                subtitle_options = [
                    SubtitleOption(
                        language=track.language,
                        name=track.name,
                        is_auto=track.is_auto,
                        formats=["vtt", "srt"],
                    )
                    for track in tracks
                ]
        except bilibili_subtitles.BilibiliSubtitleError as exc:
            logger.warning("B站公开字幕轨道获取失败，使用 yt-dlp 结果 url=%s reason=%s", url, exc)

    return ParseResponse(
        url=url,
        title=title,
        thumbnail=info.get("thumbnail"),
        duration=int(info["duration"]) if info.get("duration") else None,
        uploader=info.get("uploader") or info.get("channel"),
        platform=info.get("extractor_key") or info.get("extractor") or "unknown",
        webpage_url=info.get("webpage_url") or url,
        formats=formats,
        subtitles=subtitle_options,
    )


def _subtitle_languages(info: dict[str, Any], is_auto: bool) -> list[str]:
    key = "automatic_captions" if is_auto else "subtitles"
    tracks = info.get(key) or {}
    return sorted(str(language) for language in tracks if language)


def _pick_subtitle_file(out_dir: Path) -> Optional[Path]:
    """在字幕临时目录里挑出真正落盘的字幕文件，没有则返回 None。

    刻意**不按调用方请求的格式**筛选，而是按 `_READABLE_SUBTITLE_SUFFIXES`
    里的全部后缀筛选并取体积最大的一个：yt-dlp 的落盘后缀由字幕项自身的
    `ext` 决定，`subtitlesformat` 只是偏好（详见该常量的注释）。B站 只提供
    srt，请求 vtt 时实际写出的是 `.srt`——只认请求格式会把「已取到字幕」
    误判成「平台未返回字幕正文」。
    """
    if not out_dir.is_dir():
        return None
    files = [
        path
        for path in out_dir.iterdir()
        if path.is_file() and path.suffix.lower() in _READABLE_SUBTITLE_SUFFIXES
    ]
    if not files:
        return None
    return max(files, key=lambda path: path.stat().st_size)


def _cached_subtitle_from_info(
    info: dict[str, Any],
    language: Optional[str],
    is_auto: bool,
    output_format: str,
) -> Optional[SubtitleResult]:
    """从刚完成的解析结果直接读取字幕，避免短时间重复访问 YouTube 提取器。"""
    key = "automatic_captions" if is_auto else "subtitles"
    tracks = info.get(key) or {}
    selected_language = language or (next(iter(tracks), None) if isinstance(tracks, dict) else None)
    if not selected_language or not isinstance(tracks, dict):
        return None
    entries = tracks.get(selected_language) or []
    if not isinstance(entries, list):
        return None

    preferred_exts = [output_format, "vtt", "srt"]
    selected: Optional[dict[str, Any]] = None
    for ext in preferred_exts:
        selected = next(
            (
                item for item in entries
                if isinstance(item, dict) and item.get("url") and str(item.get("ext", "")).lower() == ext
            ),
            None,
        )
        if selected:
            break
    if selected is None:
        selected = next(
            (item for item in entries if isinstance(item, dict) and item.get("url") and str(item.get("ext", "")).lower() in {"vtt", "srt"}),
            None,
        )
    if selected is None:
        return None

    subtitle_url = str(selected["url"])
    request = Request(
        subtitle_url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
            "Accept": "text/vtt,text/plain,application/json;q=0.9,*/*;q=0.8",
        },
    )
    with urlopen(request, timeout=30) as response:
        raw = response.read(8 * 1024 * 1024 + 1)
    if len(raw) > 8 * 1024 * 1024:
        raise SubtitleError("字幕文件过大，暂时无法处理")
    content = raw.decode("utf-8-sig")
    source_format = str(selected.get("ext", "")).lower()
    if source_format not in {"vtt", "srt"} or not content.strip():
        return None
    if source_format != output_format:
        content = bilibili_subtitles.format_cues(parse_subtitle(content), output_format)
    if not content.strip():
        return None
    return SubtitleResult(
        title=info.get("title") or "未命名视频",
        language=str(selected_language),
        is_auto=is_auto,
        format=output_format,
        content=content,
    )


def extract_subtitle(
    url: str,
    language: Optional[str],
    is_auto: bool,
    output_format: str,
) -> SubtitleResult:
    """提取单条字幕，返回 VTT 或 SRT 正文，不下载视频。"""
    url = _normalize_url(url)
    cached_info = _cached_youtube_info(url)
    if cached_info is not None:
        try:
            cached_result = _cached_subtitle_from_info(cached_info, language, is_auto, output_format)
        except (OSError, UnicodeDecodeError, ValueError, SubtitleError) as exc:
            logger.info("复用解析字幕结果失败，回退 yt-dlp url=%s reason=%s", url, exc)
        else:
            if cached_result is not None:
                logger.info("总结字幕复用解析结果 url=%s language=%s auto=%s", url, language, is_auto)
                return cached_result

    if bilibili_subtitles.is_bilibili_url(url):
        try:
            tracks = bilibili_subtitles.list_tracks(url)
        except bilibili_subtitles.BilibiliSubtitleError as exc:
            logger.warning("B站公开字幕提取失败，尝试 yt-dlp 回退 url=%s reason=%s", url, exc)
            tracks = []
        if tracks:
            candidates = [track for track in tracks if track.is_auto == is_auto]
            if language:
                candidates = [track for track in candidates if track.language == language]
            if candidates:
                # 未指定语言时中文优先，同语言人工/AI 的选择由 is_auto 决定。
                candidates.sort(key=lambda track: (not track.language.lower().removeprefix("ai-").startswith("zh"), track.language))
                track = candidates[0]
                try:
                    subtitle = bilibili_subtitles.fetch_subtitle(track, url)
                except bilibili_subtitles.BilibiliSubtitleError as exc:
                    raise SubtitleError(str(exc), status_code=502) from exc
                return SubtitleResult(
                    title=track.title,
                    language=track.language,
                    is_auto=track.is_auto,
                    format=output_format,
                    content=bilibili_subtitles.format_cues(subtitle.cues, output_format),
                )

    opts = _base_opts(url)
    # yt-dlp 基类只有开启字幕开关才会调用提取器的字幕探测逻辑；
    # 这里要与 probe() 一致，否则解析页面有轨道、取正文却报告没有。
    opts["writesubtitles"] = True
    if is_auto:
        opts["writeautomaticsub"] = True
    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except (DownloadError, ExtractorError) as exc:
        message, status = _humanize_error(str(exc))
        raise SubtitleError(message, status_code=status) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("读取字幕信息失败 url=%s", url)
        raise SubtitleError(f"字幕解析失败：{exc}", status_code=500) from exc

    if not info:
        raise SubtitleError("未能获取视频信息，请确认链接是否有效")
    if info.get("_type") == "playlist":
        entries = [entry for entry in (info.get("entries") or []) if entry]
        if not entries:
            raise SubtitleError("该链接不包含可下载的视频")
        info = entries[0]

    languages = _subtitle_languages(info, is_auto)
    selected_language = language or (languages[0] if languages else None)
    if not selected_language or selected_language not in languages:
        kind = "自动生成" if is_auto else "人工"
        # 用 NoSubtitleError 而不是普通 SubtitleError：这类失败是「平台上确实没有」，
        # 提示文案要落到平台层面（登录态、平台不提供字幕），而不是让用户重试。
        raise NoSubtitleError(f"该视频没有可用的{kind}字幕{f'（{language}）' if language else ''}")

    with tempfile.TemporaryDirectory(prefix="vidgrab-subtitle-") as temp_dir:
        out_dir = Path(temp_dir)
        opts = _base_opts(url)
        opts.update(
            {
                "skip_download": True,
                "writesubtitles": not is_auto,
                "writeautomaticsub": is_auto,
                "subtitleslangs": [selected_language],
                "subtitlesformat": output_format,
                "outtmpl": {"default": str(out_dir / "%(id)s.%(ext)s")},
            }
        )
        try:
            with YoutubeDL(opts) as ydl:
                ydl.extract_info(url, download=True)
        except (DownloadError, ExtractorError) as exc:
            message, status = _humanize_error(str(exc))
            raise SubtitleError(message, status_code=status) from exc
        except OSError as exc:
            raise SubtitleError(f"写入字幕文件失败：{exc}", status_code=500) from exc
        except Exception as exc:  # noqa: BLE001
            logger.exception("下载字幕失败 url=%s language=%s", url, selected_language)
            raise SubtitleError(f"字幕下载失败：{exc}", status_code=500) from exc

        # 落盘后缀由字幕项自身的 ext 决定，所以这里按实际后缀挑选而不是按
        # 调用方请求的格式（说明见 _pick_subtitle_file）。
        target = _pick_subtitle_file(out_dir)
        if target is None:
            raise SubtitleError("平台未返回字幕正文，请稍后重试")
        try:
            content = target.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            raise SubtitleError(f"读取字幕正文失败：{exc}", status_code=500) from exc
        # 返回实际落盘的格式，而不是请求的格式：调用方据此决定展示与后续处理
        actual_format = target.suffix.lstrip(".").lower()

    if not content.strip():
        raise SubtitleError("字幕正文为空，请尝试其它语言")
    return SubtitleResult(
        title=info.get("title") or "未命名视频",
        language=selected_language,
        is_auto=is_auto,
        format=actual_format,
        content=content,
    )


def extract_best_subtitle(
    url: str,
    language: Optional[str] = None,
    is_auto: bool = False,
    output_format: str = "vtt",
) -> SubtitleResult:
    """按「指定类型优先、另一类型兜底」的顺序取字幕。

    很多视频只有自动字幕而没有人工字幕（反之亦然）。用户没有指定语言时，
    严格只试一种类型会白白错过另一边的可用字幕，因此这里做一次降级重试：
    第一次失败且用户未指定语言时，自动换另一种字幕类型再试一次。
    最多两次网络请求，且只在第一次确实失败时才产生第二次。
    """
    try:
        return extract_subtitle(url, language, is_auto, output_format)
    except SubtitleError as first_error:
        # 用户点名了具体语言就不要自作主张换轨道，否则可能拿到他不要的语言
        if language:
            raise
        try:
            return extract_subtitle(url, None, not is_auto, output_format)
        except SubtitleError:
            # 两种类型都没有，抛出第一次的错误：它的措辞更贴近用户的选择
            raise first_error from None


# --------------------------------------------------------------------------
# 下载
# --------------------------------------------------------------------------


def _resolve_format_string(format_id: Optional[str]) -> dict[str, Any]:
    """把 format_id 令牌翻译成 yt-dlp 选项。

    返回的字典会被合并进 ydl_opts，可能包含 format、postprocessors 等。

    格式优先级设计为偏好 mp4 + m4a，让多数用户拿到可直接播放的 MP4 文件；
    没有 mp4 时才回退到任意可用格式。
    """
    if not format_id or format_id == FORMAT_BEST:
        return {
            "format": "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
            "merge_output_format": "mp4",
        }

    if format_id == FORMAT_AUDIO_MP3:
        return {
            "format": "bestaudio/best",
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
        }

    if format_id == FORMAT_AUDIO_M4A:
        return {"format": "bestaudio[ext=m4a]/bestaudio/best"}

    # 具体的 format_id。可能是 "30080" 或 "30080+bestaudio/best"。
    if "+" in format_id:
        # 已经是合并表达式，直接使用
        return {"format": format_id, "merge_output_format": "mp4"}

    # 单个格式 id：判断它是否自带音频，决定要不要补音轨
    return {"format": f"{format_id}+bestaudio/{format_id}/best", "merge_output_format": "mp4"}


def subtitle_embed_supported(format_id: Optional[str]) -> bool:
    """这个档位是否能内嵌字幕。

    纯音频档位不能带字幕轨：yt-dlp 的 `FFmpegEmbedSubtitle` 只接受
    mp4/mov/m4a/webm/mkv/mka（见 `yt_dlp/postprocessor/ffmpeg.py` 的
    `SUPPORTED_EXTS`），而把字幕塞进只有声音的文件没有产品意义。
    抖音直链拿到的已是平台封装好的 MP4，也不做二次封装。
    """
    if not format_id:
        return True
    if format_id in (FORMAT_AUDIO_MP3, FORMAT_AUDIO_M4A):
        return False
    if format_id.startswith(DOUYIN_DIRECT_PREFIX):
        return False
    return True


def _subtitle_opts(language: str, is_auto: bool) -> dict[str, Any]:
    """组装「把平台字幕内嵌进视频」的 yt-dlp 选项。

    只请求用户选中的那一条轨道，避免额外下载无关字幕。
    注意这里**没有** `embedsubtitles` 开关，它必须由调用方显式注册后处理器，
    原因见 `download()` 里的注释。
    """
    return {
        "writesubtitles": not is_auto,
        "writeautomaticsub": is_auto,
        "subtitleslangs": [language],
        "subtitlesformat": _EMBED_SUBTITLE_FORMAT,
    }


def _embed_external_subtitle(filepath: Path, content: str, language: str) -> bool:
    """将 B站公开接口拿到的字幕内嵌进成品，不在下载目录保留外挂文件。"""
    ext = filepath.suffix.lower()
    if ext not in (".mp4", ".mov", ".mkv", ".webm"):
        logger.warning("视频容器不支持 B站字幕内嵌 file=%s", filepath.name)
        return False
    try:
        tools = resolve_ffmpeg()
    except Exception as exc:  # noqa: BLE001
        logger.warning("B站字幕内嵌失败：ffmpeg 不可用 reason=%s", exc)
        return False
    if not tools.ffmpeg:
        return False

    subtitle_file = filepath.with_name(filepath.stem + ".embed-subtitle.vtt")
    output = filepath.with_name(filepath.stem + ".embed-tmp" + ext)
    codec = "mov_text" if ext in (".mp4", ".mov") else ("webvtt" if ext == ".webm" else "srt")
    try:
        subtitle_file.write_text(content, encoding="utf-8")
        result = subprocess.run(
            [tools.ffmpeg, "-y", "-v", "error", "-i", str(filepath), "-i", str(subtitle_file),
             "-map", "0", "-map", "1:0", "-c", "copy", "-c:s", codec,
             "-metadata:s:s:0", f"language={language.removeprefix('ai-')}", str(output)],
            capture_output=True, text=True, timeout=180,
        )
        if result.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
            logger.warning("B站字幕内嵌失败 file=%s stderr=%s", filepath.name, (result.stderr or "")[:400])
            return False
        if not _probe_embedded_subtitle(output):
            logger.warning("B站字幕内嵌后未检测到字幕流 file=%s", filepath.name)
            return False
        os.replace(output, filepath)
        return True
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("B站字幕内嵌失败 file=%s reason=%s", filepath.name, exc)
        return False
    finally:
        subtitle_file.unlink(missing_ok=True)
        output.unlink(missing_ok=True)


def _probe_embedded_subtitle(filepath: Path) -> bool:
    """用 ffprobe 确认产物里真的有字幕流。

    不信任 yt-dlp 的返回值：字幕下载失败（平台限流、需要登录态、轨道已下架）
    在 yt-dlp 里通常只是一条 warning，视频本身仍然下载成功。界面要如实显示
    「已内嵌字幕」，因此以产物里的实际字幕流为准。
    """
    try:
        info = resolve_ffmpeg()
    except Exception:  # noqa: BLE001 - 探测失败不应影响已经完成的下载
        logger.warning("探测内嵌字幕失败：ffprobe 不可用")
        return False
    if not info.ffprobe:
        return False

    try:
        result = subprocess.run(
            [
                info.ffprobe,
                "-v", "error",
                "-select_streams", "s",
                "-show_entries", "stream=index",
                "-print_format", "json",
                str(filepath),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("探测内嵌字幕失败 file=%s reason=%s", filepath.name, exc)
        return False

    if result.returncode != 0:
        logger.warning("探测内嵌字幕失败 file=%s stderr=%s", filepath.name, (result.stderr or "").strip())
        return False

    # 输出形如 {"streams": [{"index": 2}]}，没有任何流时 streams 为空数组
    return '"index"' in (result.stdout or "")


def _collect_output_files(out_dir: Path) -> list[Path]:
    """收集目录中已完成的产物，排除临时文件与字幕中间产物。"""
    if not out_dir.is_dir():
        return []
    files = []
    for p in out_dir.iterdir():
        if not p.is_file():
            continue
        if p.name.endswith(_TEMP_SUFFIXES):
            continue
        # 字幕文件不是「正片」：调用方用「体积最大的文件」定位产物，
        # 把 .vtt/.srt 排除掉，免得它们参与比较。
        if p.name.endswith(_SUBTITLE_SUFFIXES):
            continue
        files.append(p)
    return files


def _direct_http_message(status_code: int) -> str:
    """把抖音直链的 HTTP 错误转成可读中文提示。"""
    if status_code in (401, 403):
        return "抖音直链已过期或被拒绝，请重新解析后再下载"
    if status_code == 404:
        return "抖音直链已失效，请重新解析后再下载"
    if status_code >= 500:
        return "抖音服务器暂时不可用，请稍后重试"
    return f"抖音直链下载失败（HTTP {status_code}）"


def _download_direct_url(
    aweme_id: str,
    direct_url: str,
    out_dir: Path,
    *,
    title_hint: Optional[str],
    cancel_event: threading.Event,
    on_progress: Callable[[ProgressInfo], None],
) -> DownloadResult:
    """直接下载抖音直链（平台返回的完整 MP4）。

    直链带时效签名，且 CDN 校验 Referer，因此统一走 curl_cffi 浏览器指纹请求。
    """
    try:
        from curl_cffi import requests as curl_requests
    except Exception as exc:  # noqa: BLE001
        raise DownloadFailed(f"缺少 curl_cffi 依赖，无法下载抖音直链：{exc}") from exc

    out_dir.mkdir(parents=True, exist_ok=True)

    title = (title_hint or f"抖音视频 {aweme_id}").strip() or f"抖音视频 {aweme_id}"
    stem = sanitize_filename(f"{title} [{aweme_id}]", restricted=False)
    if len(stem) > _MAX_STEM_LENGTH:
        stem = stem[:_MAX_STEM_LENGTH]
    target = out_dir / f"{stem}.mp4"
    # 用 .part 后缀写临时文件，取消或失败时能被 cleanup_partial_files 清理
    temp = out_dir / f"{stem}.mp4.part"

    started = time.monotonic()
    downloaded = 0
    total: Optional[int] = None

    try:
        # 注意：curl_cffi 的 Response 不支持 with 语法，需显式 close
        response = curl_requests.get(
            direct_url,
            stream=True,
            timeout=60,
            # 抖音 CDN 对客户端指纹敏感，用浏览器指纹请求
            impersonate="chrome",
            headers=douyin_browser.direct_headers(),
        )
        try:
            if response.status_code != 200:
                raise DownloadFailed(_direct_http_message(response.status_code))

            length_header = response.headers.get("content-length")
            if length_header and str(length_header).isdigit():
                total = int(length_header)

            with temp.open("wb") as handle:
                for chunk in response.iter_content(256 * 1024):
                    if cancel_event.is_set():
                        raise DownloadCancelled("用户取消下载")
                    if not chunk:
                        continue
                    handle.write(chunk)
                    downloaded += len(chunk)

                    elapsed = max(time.monotonic() - started, 0.001)
                    speed = downloaded / elapsed
                    eta = int((total - downloaded) / speed) if total and speed > 0 else None
                    on_progress(
                        ProgressInfo(
                            status="downloading",
                            downloaded_bytes=downloaded,
                            total_bytes=total,
                            speed=speed,
                            eta=max(eta, 0) if eta is not None else None,
                            elapsed=elapsed,
                            filename=str(target),
                            stream_index=1,
                            phase="下载视频流",
                        )
                    )
        finally:
            response.close()
    except DownloadCancelled:
        temp.unlink(missing_ok=True)
        raise
    except DownloadFailed:
        temp.unlink(missing_ok=True)
        raise
    except Exception as exc:  # noqa: BLE001 - 网络异常统一转成可读提示
        temp.unlink(missing_ok=True)
        logger.warning("抖音直链下载失败 url=%s reason=%s", direct_url, exc)
        raise DownloadFailed(f"抖音直链下载失败：{exc}") from exc

    if not temp.is_file() or temp.stat().st_size == 0:
        temp.unlink(missing_ok=True)
        raise DownloadFailed("抖音直链下载未产生有效文件")

    os.replace(temp, target)
    filesize = target.stat().st_size
    logger.info("抖音直链下载完成 file=%s size=%d", target.name, filesize)

    on_progress(
        ProgressInfo(
            status="stream_finished",
            downloaded_bytes=filesize,
            total_bytes=filesize,
            elapsed=time.monotonic() - started,
            filename=str(target),
            stream_index=1,
            phase="下载视频流已完成",
        )
    )

    return DownloadResult(
        filepath=str(target),
        filesize=filesize,
        title=title,
        platform="Douyin",
    )


def download(
    url: str,
    format_id: Optional[str],
    out_dir: Path,
    *,
    cancel_event: threading.Event,
    on_progress: Callable[[ProgressInfo], None],
    title_hint: Optional[str] = None,
    subtitle_language: Optional[str] = None,
    subtitle_is_auto: bool = False,
) -> DownloadResult:
    """执行下载。**必须在独立线程中调用**，会阻塞直到完成。

    Args:
        url: 视频链接。
        format_id: 清晰度档位 id，可为特殊令牌（见模块顶部常量），
            也可以是抖音浏览器适配器产出的直链档位（`douyin::` 前缀）。
        out_dir: 输出目录，通常为 downloads/<job_id>/。
        cancel_event: 取消信号，置位后会在下次进度回调时中断下载。
        on_progress: 进度回调，在下载线程中被调用，实现需线程安全。
        title_hint: 解析阶段已知的标题，直链下载时用于命名产物。
        subtitle_language: 要内嵌的字幕语言码，为空表示不内嵌字幕。
        subtitle_is_auto: 该轨道是否为平台自动生成（决定用 writesubtitles
            还是 writeautomaticsub）。

    Raises:
        DownloadCancelled: 用户主动取消。
        DownloadFailed: 其它失败，message 为可读信息。
    """
    direct = douyin_browser.parse_format_id(format_id)
    if direct:
        return _download_direct_url(
            direct[0],
            direct[1],
            out_dir,
            title_hint=title_hint,
            cancel_event=cancel_event,
            on_progress=on_progress,
        )

    url = _normalize_url(url)
    out_dir.mkdir(parents=True, exist_ok=True)
    captured: dict[str, Any] = {}
    # 合并下载时 yt-dlp 会先下视频流再下音频流，用临时文件名变化来识别换流。
    stream_state: dict[str, Any] = {"tmpfilename": None, "index": 1}

    def _track_stream(tmpfilename: Optional[str]) -> int:
        """根据临时文件名变化判断是否进入下一路流。"""
        if not tmpfilename:
            return stream_state["index"]
        if stream_state["tmpfilename"] is None:
            stream_state["tmpfilename"] = tmpfilename
        elif tmpfilename != stream_state["tmpfilename"]:
            stream_state["tmpfilename"] = tmpfilename
            stream_state["index"] += 1
        return stream_state["index"]

    def _phase_label(index: int) -> str:
        return "下载视频流" if index == 1 else "下载音频流"

    def _hook(payload: dict[str, Any]) -> None:
        # 取消检查放在最前面：置位后立刻中断，不再写入进度
        if cancel_event.is_set():
            raise DownloadCancelled("用户取消下载")

        status = payload.get("status")
        if status == "downloading":
            total = payload.get("total_bytes") or payload.get("total_bytes_estimate")
            index = _track_stream(payload.get("tmpfilename"))
            on_progress(
                ProgressInfo(
                    status="downloading",
                    downloaded_bytes=int(payload.get("downloaded_bytes") or 0),
                    total_bytes=int(total) if total else None,
                    speed=payload.get("speed"),
                    eta=int(payload["eta"]) if payload.get("eta") is not None else None,
                    elapsed=payload.get("elapsed"),
                    filename=payload.get("filename"),
                    stream_index=index,
                    phase=_phase_label(index),
                )
            )
        elif status == "finished":
            # 这一路流下完了，但可能还有下一路（音频流）要下，
            # 也可能马上进入合并/转码后处理。这里刻意不把状态标成
            # postprocessing：因为还不知道后续是继续下载还是真的开始处理，
            # 由 jobs.py 依据后续回调决定，避免界面提前显示「处理中」。
            total = payload.get("total_bytes") or payload.get("total_bytes_estimate")
            index = _track_stream(payload.get("tmpfilename"))
            on_progress(
                ProgressInfo(
                    status="stream_finished",
                    downloaded_bytes=int(payload.get("downloaded_bytes") or 0),
                    total_bytes=int(total) if total else None,
                    elapsed=payload.get("elapsed"),
                    filename=payload.get("filename"),
                    stream_index=index,
                    phase=f"{_phase_label(index)}已完成",
                )
            )
            captured["pre_pp_filename"] = payload.get("filename")
        elif status == "error":
            captured["hook_error"] = True

    def _pp_hook(payload: dict[str, Any]) -> None:
        if cancel_event.is_set():
            raise DownloadCancelled("用户取消下载")
        status = payload.get("status")
        if status in ("started", "processing"):
            pp_name = payload.get("postprocessor") or ""
            phase = "转码中" if "Audio" in pp_name else "合并中"
            on_progress(
                ProgressInfo(
                    status="postprocessing",
                    stream_index=stream_state["index"],
                    phase=phase,
                )
            )

    # B站 的 dm/view 可在匿名状态下提供 CC／AI 字幕，而 yt-dlp 所用的
    # player/wbi/v2 可能返回空表。优先使用专用来源；确实不可用时继续走
    # yt-dlp 原有后处理器（例如配置 Cookie 的视频）。
    embed_subtitle = bool(subtitle_language) and subtitle_embed_supported(format_id)
    direct_subtitle: Optional[str] = None
    if embed_subtitle and bilibili_subtitles.is_bilibili_url(url):
        try:
            tracks = bilibili_subtitles.list_tracks(url)
            selected = next((track for track in tracks
                             if track.language == subtitle_language and track.is_auto == subtitle_is_auto), None)
            if selected:
                direct_subtitle = bilibili_subtitles.format_cues(
                    bilibili_subtitles.fetch_subtitle(selected, url).cues, "vtt"
                )
        except bilibili_subtitles.BilibiliSubtitleError as exc:
            logger.warning("B站公开字幕获取失败，尝试 yt-dlp 下载回退 reason=%s", exc)

    opts = _base_opts(url)
    opts.update(_filename_opts(out_dir))
    opts.update(_resolve_format_string(format_id))
    opts["progress_hooks"] = [_hook]
    opts["postprocessor_hooks"] = [_pp_hook]

    # 字幕内嵌：只在用户指定了轨道、且这个档位装得下字幕轨时才加。
    # 纯音频档位与抖音直链会在这里被挡掉（见 subtitle_embed_supported）。
    if embed_subtitle and direct_subtitle is None:
        opts.update(_subtitle_opts(subtitle_language or "", subtitle_is_auto))
        # FFmpegEmbedSubtitle 必须显式注册。`embedsubtitles` 这个开关只在
        # yt-dlp 的命令行参数层被翻译成后处理器（yt_dlp/__init__.py 的
        # get_postprocessors()），以库方式调用 YoutubeDL 时它不会被读取，
        # 表现是字幕下载到了磁盘却始终没有嵌进视频（已实测确认）。
        # already_have_subtitle=False 表示嵌入完成后删除外挂字幕文件，
        # 与本产品「只内嵌、不额外产生字幕文件」的语义一致。
        opts.setdefault("postprocessors", []).append(
            {"key": "FFmpegEmbedSubtitle", "already_have_subtitle": False}
        )

    logger.info(
        "开始下载 url=%s format=%s out=%s subtitle=%s",
        url,
        format_id or FORMAT_BEST,
        out_dir,
        f"{subtitle_language}{'(auto)' if subtitle_is_auto else ''}" if embed_subtitle else "无",
    )

    try:
        # 关键：每次调用都创建独立实例，保证线程安全
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except DownloadCancelled:
        raise
    except (DownloadError, ExtractorError) as exc:
        message, _ = _humanize_error(str(exc))
        logger.warning("下载失败 url=%s reason=%s", url, exc)
        raise DownloadFailed(message) from exc
    except OSError as exc:
        # 磁盘空间不足、权限不足等
        logger.exception("下载时发生文件系统错误 url=%s", url)
        raise DownloadFailed(f"写入文件失败：{exc}") from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("下载时发生未预期错误 url=%s", url)
        raise DownloadFailed(f"下载失败：{exc}") from exc

    if not info:
        raise DownloadFailed("下载未产生任何输出")

    if info.get("_type") == "playlist":
        entries = [e for e in (info.get("entries") or []) if e]
        if entries:
            info = entries[0]

    # 定位产物文件。后处理（如 MP3 转码）会改变扩展名，
    # 因此以目录扫描为准，prepare_filename 仅作兜底。
    files = _collect_output_files(out_dir)
    filepath: Optional[Path] = None

    if files:
        # 多个文件时取体积最大的，通常是正片而非封面或字幕
        filepath = max(files, key=lambda p: p.stat().st_size)
    else:
        try:
            with YoutubeDL(_base_opts()) as ydl_probe:
                guess = ydl_probe.prepare_filename(info)
            candidate = Path(guess)
            if candidate.is_file():
                filepath = candidate
        except Exception:  # noqa: BLE001 - 兜底逻辑失败不应掩盖主流程
            logger.warning("兜底定位文件失败")

    if filepath is None or not filepath.is_file():
        raise DownloadFailed("下载已完成但未能定位输出文件")

    filesize = filepath.stat().st_size
    if filesize == 0:
        raise DownloadFailed("输出文件为空，可能下载过程中断")

    # 字幕是「尽力而为」：平台限流、需要登录态或轨道已下架时，yt-dlp 只在
    # 日志里留一条 warning，视频本身照样下完。因此这里不抛错，只如实记录
    # 产物里到底有没有字幕轨，交给界面展示。
    subtitle_embedded = False
    if embed_subtitle:
        if direct_subtitle is not None:
            _embed_external_subtitle(filepath, direct_subtitle, subtitle_language or "")
        subtitle_embedded = _probe_embedded_subtitle(filepath)
        if not subtitle_embedded:
            logger.warning(
                "字幕未能内嵌 file=%s language=%s auto=%s",
                filepath.name,
                subtitle_language,
                subtitle_is_auto,
            )

    logger.info(
        "下载完成 file=%s size=%d subtitle_embedded=%s",
        filepath.name,
        filesize,
        subtitle_embedded,
    )

    return DownloadResult(
        filepath=str(filepath),
        filesize=filesize,
        title=info.get("title") or "未命名视频",
        thumbnail=info.get("thumbnail"),
        platform=info.get("extractor_key") or info.get("extractor"),
        subtitle_embedded=subtitle_embedded,
    )


def cleanup_partial_files(out_dir: Path) -> None:
    """清理未完成的中间产物。取消或失败后调用。

    需要清理的不只是 .part 这类临时文件：合并下载时 yt-dlp 会先把每一路流
    下载成 `<标题>.f<格式ID>.<扩展名>` 这样的独立文件，等两路都下完才合并。
    若在合并前取消，这些中间文件会原样留在磁盘上（实测残留 9.2MB）。

    因此规则是：保留 job.json（任务记录）与最终产物，其余一律删除。
    判断「最终产物」的依据是与 yt-dlp 默认模板一致的 `<标题> [<id>].<ext>` 形式：
    中间文件的文件名里含 `.f<数字>.` 片段，最终产物没有。
    """
    if not out_dir.is_dir():
        return

    for p in out_dir.iterdir():
        if not p.is_file():
            continue
        if p.name == "job.json" or p.name.startswith("job.json."):
            continue
        # 总结结果也属于要保留的产物，不是下载中间文件
        if p.name == "summary.json" or p.name.startswith("summary.json."):
            continue

        name = p.name
        is_temp = name.endswith(_TEMP_SUFFIXES)
        # 中间流文件：形如 "标题 [BV1xx].f30016.mp4"
        is_stream_fragment = _STREAM_FRAGMENT_RE.search(name) is not None
        # 字幕只是内嵌前的中间产物：正常完成时 yt-dlp 会自己删掉
        # （见 _subtitle_opts 里的 no-keep-subs），取消或失败时就会残留。
        is_subtitle_file = name.endswith(_SUBTITLE_SUFFIXES)

        if not (is_temp or is_stream_fragment or is_subtitle_file):
            continue

        try:
            p.unlink()
            logger.debug("清理中间文件 %s", name)
        except OSError as exc:
            logger.warning("清理中间文件失败 %s: %s", p, exc)
