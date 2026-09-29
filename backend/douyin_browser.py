"""抖音浏览器适配器。

为什么需要它（见 `docs/开发文档.md` 第四部分）：

抖音的 `aweme/v1/web/aweme/detail/` 接口要求页面脚本生成的签名参数（a_bogus）
以及新鲜会话。yt-dlp 与纯 HTTP 客户端（含 curl_cffi 浏览器指纹）都会被 WAF
拦截，表现为 HTTP 200 但响应体为空，yt-dlp 因此抛出
`Fresh cookies (not necessarily logged in) are needed`。

本模块改用真实浏览器执行页面脚本：在无头 Edge/Chrome 中打开视频页，直接读取
页面自身发出的那次 `aweme/detail` 响应（由页面 JS 完成签名），从中取出标题、
封面、时长与各档清晰度直链，再交给现有下载链路。

设计约束：
- 只在抖音链接上启用，其它平台继续走 yt-dlp。
- 依赖缺失（未装 playwright 或无系统浏览器）时返回不可用，由调用方降级回 yt-dlp。
- **不修改 yt-dlp 源码**，也不引入第三方在线解析服务。
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
import time
from dataclasses import dataclass
from typing import Any, Iterator, Optional
from urllib.parse import parse_qs, urlparse

from .models import FormatKind, FormatOption, ParseResponse

logger = logging.getLogger(__name__)

# 直链档位的 format_id 前缀，格式为 `douyin::<aweme_id>::<直链>`。
# 下载链路据此识别「这是一条抖音直链，直接 HTTP 拉取即可」，不再交给 yt-dlp。
DOUYIN_DIRECT_PREFIX = "douyin::"

# 页面自身请求详情接口的地址特征，用于拦截响应
_DETAIL_API_MARKER = "aweme/v1/web/aweme/detail"

# 一次解析里等待详情响应的最长时间（秒）
_DEFAULT_WAIT_SECONDS = 20.0

# 无头浏览器可执行文件的候选路径。优先 Edge：Windows 默认安装且无需额外授权。
_BROWSER_CANDIDATES: tuple[str, ...] = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/microsoft-edge",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
)

# 用于渲染的桌面视口，与真实浏览器一致，避免触发移动版布局
_VIEWPORT = {"width": 1400, "height": 900}

# 直链 CDN 校验来源页，缺失时可能返回 403
_DIRECT_HEADERS = {
    "Referer": "https://www.douyin.com/",
    "Accept": "*/*",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


class DouyinBrowserError(Exception):
    """浏览器取流失败，message 为面向用户的中文提示。"""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass
class DouyinDirectFormat:
    """一档可直接 HTTP 下载的视频直链。"""

    format_id: str
    label: str
    url: str
    width: Optional[int]
    height: Optional[int]
    filesize: Optional[int]
    bitrate_kbps: Optional[int]


def is_douyin_url(url: str) -> bool:
    """判断是否为抖音链接（含短链域名）。"""
    host = (urlparse(url).hostname or "").lower()
    return host == "douyin.com" or host.endswith(".douyin.com")


# 详情页路径特征：只有这些页面会请求 aweme/detail 接口
_DETAIL_PATH_MARKERS = ("/video/", "/note/", "/slides/")

# 从查询参数里取作品 id 的键名。抖音推荐流、搜索页、用户页都用 modal_id
# 标识「当前弹窗里正在播放的那个作品」。
_MODAL_ID_KEYS = ("modal_id", "aweme_id", "vid")


def extract_video_id(url: str) -> Optional[str]:
    """从抖音链接里取出作品 id（aweme_id）。

    支持两类形式：
    - 详情页路径：`/video/<id>`、`/note/<id>`、`/slides/<id>`
    - 弹窗式页面：`/jingxuan?modal_id=<id>`、`/search/xxx?modal_id=<id>`、
      `/user/<sec_uid>?modal_id=<id>`
    """
    parsed = urlparse(url)
    for marker in _DETAIL_PATH_MARKERS:
        if marker in parsed.path:
            candidate = parsed.path.split(marker, 1)[1].split("/", 1)[0]
            if candidate.isdigit():
                return candidate

    query = parse_qs(parsed.query)
    for key in _MODAL_ID_KEYS:
        for value in query.get(key, []):
            if value.isdigit():
                return value
    return None


def canonical_page_url(url: str) -> str:
    """把弹窗式抖音链接归一成标准详情页地址。

    推荐流（`/jingxuan?modal_id=`）、搜索页、用户页都只在打开弹窗时才按需请求
    详情接口，且请求时机不确定；标准详情页 `/video/<id>` 一定会在加载时请求，
    监听成功率与耗时都明显更好。无法提取作品 id 时原样返回。
    """
    if any(marker in urlparse(url).path for marker in _DETAIL_PATH_MARKERS):
        return url
    aweme_id = extract_video_id(url)
    if not aweme_id:
        return url
    return f"https://www.douyin.com/video/{aweme_id}"


def find_browser() -> Optional[str]:
    """返回本机可用的 Chromium 系浏览器路径，找不到时返回 None。"""
    for name in ("msedge", "chrome", "chromium", "google-chrome", "microsoft-edge"):
        located = shutil.which(name)
        if located:
            return located
    for candidate in _BROWSER_CANDIDATES:
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def is_available() -> bool:
    """浏览器适配是否可用：playwright 可导入且存在系统浏览器。"""
    try:
        import playwright.sync_api  # noqa: F401
    except Exception:  # noqa: BLE001 - 依赖缺失即视为不可用
        return False
    return find_browser() is not None


def _playwright_guard() -> None:
    """Playwright 同步 API 不能在已运行事件循环的线程里调用。

    解析与下载都在工作线程中执行（`asyncio.to_thread` / 线程池），正常情况下
    没有运行中的事件循环；这里显式提示，避免出现难以理解的底层报错。
    """
    try:
        import asyncio

        asyncio.get_running_loop()
    except RuntimeError:
        return
    raise DouyinBrowserError("抖音解析需要独立线程执行，当前线程已绑定事件循环")


def fetch_detail(url: str, *, wait_seconds: float = _DEFAULT_WAIT_SECONDS) -> tuple[str, dict[str, Any]]:
    """在无头浏览器中打开抖音视频页，返回 (最终地址, aweme_detail)。

    页面自身会带着正确签名请求详情接口，这里只做响应监听，不伪造签名。

    Raises:
        DouyinBrowserError: 浏览器不可用、超时或页面未返回详情数据。
    """
    _playwright_guard()

    executable = find_browser()
    if not executable:
        raise DouyinBrowserError("未找到可用的 Edge 或 Chrome，无法完成抖音解析")

    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # noqa: BLE001
        raise DouyinBrowserError(f"未安装 playwright，无法完成抖音解析：{exc}") from exc

    holder: dict[str, Any] = {}
    # 推荐流/搜索页等弹窗式链接先归一成标准详情页，否则页面不会主动请求详情接口。
    target_url = canonical_page_url(url)
    final_url = target_url

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=executable,
                headless=True,
                args=[
                    # 关闭「受自动化控制」标记，减少被风控识别的概率
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                ],
            )
            try:
                context = browser.new_context(locale="zh-CN", viewport=_VIEWPORT)
                try:
                    page = context.new_page()

                    def _on_response(response: Any) -> None:
                        if _DETAIL_API_MARKER not in response.url or "detail" in holder:
                            return
                        try:
                            payload = response.json()
                        except Exception:  # noqa: BLE001 - 非 JSON 响应直接忽略
                            return
                        detail = (payload or {}).get("aweme_detail")
                        if isinstance(detail, dict) and detail:
                            holder["detail"] = detail

                    page.on("response", _on_response)
                    page.goto(
                        target_url,
                        wait_until="domcontentloaded",
                        timeout=int(wait_seconds * 1000),
                    )

                    deadline = time.monotonic() + wait_seconds
                    while "detail" not in holder and time.monotonic() < deadline:
                        page.wait_for_timeout(300)
                    final_url = page.url
                finally:
                    context.close()
            finally:
                browser.close()
    except DouyinBrowserError:
        raise
    except Exception as exc:  # noqa: BLE001 - 浏览器异常统一转成可读提示
        logger.warning("抖音浏览器取流失败 url=%s reason=%s", url, exc)
        raise DouyinBrowserError(f"浏览器加载抖音页面失败：{exc}") from exc

    if "detail" not in holder:
        # 详情接口没被请求到，最常见的两种情况：作品需要登录/已下架，
        # 或页面被风控降级成「无数据」状态。给出可操作的中文提示。
        raise DouyinBrowserError(
            "未能从抖音取到该作品的播放数据。可能是作品已删除、仅作者可见，"
            "或需要登录态；可稍后重试，或在浏览器中手动打开该视频确认仍可播放"
        )
    return final_url, holder["detail"]


def _quality_dimension(width: Optional[int], height: Optional[int]) -> int:
    """清晰度档位判定用的边长。

    竖屏视频也可能返回 width=720/height=1280，取短边更贴近用户对「720p」的认知，
    与其它平台按高度归并的结果保持一致。
    """
    values = [value for value in (width, height) if isinstance(value, int) and value > 0]
    if not values:
        return 0
    return min(values)


def _quality_label(dimension: int, fallback: str) -> str:
    """抖音各档位分辨率并不总是标准值（如 540x960、576x1024），

    因此直接用短边像素数命名，保证同一视频内各档位标签唯一、不误导。
    """
    if dimension <= 0:
        return fallback
    return f"{dimension}p"


def _first_url(node: Any) -> Optional[str]:
    """从 `{"url_list": [...]}` 结构里取第一个可用地址。"""
    if not isinstance(node, dict):
        return None
    for url in node.get("url_list") or []:
        if isinstance(url, str) and url.startswith("http"):
            return url
    return None


def _iter_direct_formats(detail: dict[str, Any]) -> Iterator[tuple[str, str, str, Optional[int], Optional[int], Optional[int]]]:
    """遍历视频直链候选，产出 (基础档位名, 直链, 尺寸说明, 宽, 高, 体积)。"""
    video = detail.get("video")
    if not isinstance(video, dict):
        return

    seen_urls: set[str] = set()

    def emit(node: Any, gear: str) -> Iterator[tuple[str, str, str, Optional[int], Optional[int], Optional[int]]]:
        url = _first_url(node)
        if not url or url in seen_urls:
            return
        seen_urls.add(url)
        width = node.get("width") if isinstance(node, dict) else None
        height = node.get("height") if isinstance(node, dict) else None
        size = node.get("data_size") if isinstance(node, dict) else None
        yield gear, url, "", width if isinstance(width, int) else None, height if isinstance(height, int) else None, size if isinstance(size, int) else None

    # 平台明确给出的多码率档位：优先使用，字段最完整
    for item in video.get("bit_rate") or []:
        if not isinstance(item, dict):
            continue
        play_addr = item.get("play_addr")
        gear = str(item.get("gear_name") or "douyin")
        for entry in emit(play_addr, gear):
            yield entry

    # 兜底：主播放地址（多数情况下与最高码率档位相同）
    yield from emit(video.get("play_addr"), "play_addr")


def build_formats(detail: dict[str, Any], aweme_id: str) -> list[DouyinDirectFormat]:
    """把详情里的多档直链归并成去重后的清晰度列表（按清晰度降序）。"""
    grouped: dict[tuple[int, int], DouyinDirectFormat] = {}

    for gear, url, _note, width, height, size in _iter_direct_formats(detail):
        dimension = _quality_dimension(width, height)
        key = (dimension, 0)
        candidate = DouyinDirectFormat(
            format_id=f"{DOUYIN_DIRECT_PREFIX}{aweme_id}::{url}",
            label=_quality_label(dimension, "可用画质"),
            url=url,
            width=width,
            height=height,
            filesize=size,
            bitrate_kbps=None,
        )
        current = grouped.get(key)
        # 同一清晰度保留体积更大的那档（即更高码率）
        if current is None or (candidate.filesize or 0) > (current.filesize or 0):
            grouped[key] = candidate

    return sorted(
        grouped.values(),
        key=lambda item: (_quality_dimension(item.width, item.height), item.filesize or 0),
        reverse=True,
    )


def to_parse_response(url: str, final_url: str, detail: dict[str, Any]) -> ParseResponse:
    """把 aweme_detail 归一化成与 yt-dlp 一致的解析响应。"""
    aweme_id = str(detail.get("aweme_id") or extract_video_id(final_url) or extract_video_id(url) or "")
    formats = build_formats(detail, aweme_id)
    if not formats:
        raise DouyinBrowserError("抖音返回的视频数据里没有可下载的直链，可能该作品为图集或已下架")

    video = detail.get("video") or {}
    author = detail.get("author") or {}
    duration_ms = video.get("duration")
    duration = int(duration_ms / 1000) if isinstance(duration_ms, (int, float)) and duration_ms else None

    best = formats[0]
    # 抖音的档位本身就是平台返回的真实直链，不再额外造一个「最佳画质」条目：
    # 它与最高档位指向同一条直链，会生成重复 id 导致前端两个按钮同时显示选中。
    # 前端在缺少 __best__ 令牌时会自动选中第一个档位（即最高清晰度）。
    options: list[FormatOption] = []
    for item in formats:
        options.append(
            FormatOption(
                id=item.format_id,
                label=item.label,
                ext="mp4",
                resolution=_resolution_text(item),
                height=_quality_dimension(item.width, item.height) or None,
                filesize=item.filesize,
                has_video=True,
                has_audio=True,
                kind=FormatKind.VIDEO,
                note="无水印直链",
            )
        )
    logger.debug("抖音解析档位 aweme_id=%s best=%s size=%s", aweme_id, best.label, best.filesize)

    title = (detail.get("desc") or "").strip() or f"抖音视频 {aweme_id}"
    return ParseResponse(
        url=url,
        title=title,
        thumbnail=_first_url(video.get("cover")) or _first_url(video.get("origin_cover")),
        duration=duration,
        uploader=author.get("nickname") or author.get("unique_id"),
        platform="Douyin",
        webpage_url=final_url or url,
        formats=options,
        subtitles=[],
    )


def _resolution_text(item: DouyinDirectFormat) -> Optional[str]:
    if item.width and item.height:
        return f"{item.width}x{item.height}"
    return None


def parse_format_id(format_id: Optional[str]) -> Optional[tuple[str, str]]:
    """拆分抖音直链档位 id，返回 (aweme_id, 直链)；不是抖音档位时返回 None。"""
    if not format_id or not format_id.startswith(DOUYIN_DIRECT_PREFIX):
        return None
    payload = format_id[len(DOUYIN_DIRECT_PREFIX) :]
    aweme_id, _, direct_url = payload.partition("::")
    if not direct_url.startswith("http"):
        return None
    return aweme_id or "douyin", direct_url


def direct_headers() -> dict[str, str]:
    """直链下载需要的请求头副本。"""
    return dict(_DIRECT_HEADERS)


def platform_note() -> str:
    """供日志使用的一句话说明。"""
    return f"browser={find_browser() or 'none'} python={sys.version_info.major}.{sys.version_info.minor}"
