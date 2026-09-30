"""B站公开字幕接口适配：视频页信息 → 弹幕视图 → 字幕 JSON。

仅处理平台自带的 CC／AI 字幕，不做语音转写。字幕地址每次由 B站
接口下发，带短期签名；不得持久化签名 URL，也不得向任意地址发请求。
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse

from curl_cffi import requests as curl_requests

from .config import settings
from .subtitle_parser import Cue

logger = logging.getLogger(__name__)
_BVID_RE = re.compile(r"^BV[0-9A-Za-z]{10}$")
_MAX_JSON_BYTES = 6 * 1024 * 1024
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Referer": "https://www.bilibili.com/",
}


class BilibiliSubtitleError(Exception):
    """字幕接口的可重试故障，与确实没有字幕分开。"""


@dataclass(frozen=True)
class BilibiliTrack:
    language: str
    name: str
    is_auto: bool
    url: str
    title: str = "未命名视频"


@dataclass(frozen=True)
class BilibiliSubtitle:
    track: BilibiliTrack
    cues: list[Cue]


def is_bilibili_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    return host == "bilibili.com" or host.endswith(".bilibili.com") or host == "b23.tv"


def _trusted_subtitle_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        port = parsed.port
    except ValueError:
        # `urlparse().port` 遇到非数字或越界端口会抛 ValueError；
        # 外部字幕地址应安全拒绝，而不是把异常传播到解析接口。
        return False
    return (
        parsed.scheme == "https"
        and port in (None, 443)
        and (host == "hdslb.com" or host.endswith(".hdslb.com")
             or host == "bilibili.com" or host.endswith(".bilibili.com"))
        and parsed.username is None
        and parsed.password is None
    )


def _request_json(client: curl_requests.Session, url: str, *, params: dict[str, Any] | None = None,
                  subtitle: bool = False) -> dict[str, Any]:
    """逐次检查重定向与响应上限，不能把服务器返回的 URL 直接交给 HTTP 客户端。"""
    if subtitle and not _trusted_subtitle_url(url):
        raise BilibiliSubtitleError("字幕地址不是可信的 B站 域名")
    for _ in range(3):
        response = None
        try:
            response = client.get(url, params=params, allow_redirects=False, timeout=20,
                                  stream=True, impersonate="chrome")
            if response.status_code in (301, 302, 303, 307, 308):
                if not subtitle:
                    raise BilibiliSubtitleError("B站 视频接口发生意外重定向")
                location = response.headers.get("location")
                if not location:
                    raise BilibiliSubtitleError("字幕接口重定向没有目标地址")
                url = urljoin(url, location)
                if not _trusted_subtitle_url(url):
                    raise BilibiliSubtitleError("字幕接口重定向到非 B站 域名")
                params = None
                continue
            if response.status_code == 429:
                raise BilibiliSubtitleError("B站 请求过于频繁，请稍后重试")
            response.raise_for_status()
            chunks: list[bytes] = []
            size = 0
            for chunk in response.iter_content(64 * 1024):
                size += len(chunk)
                if size > _MAX_JSON_BYTES:
                    raise BilibiliSubtitleError("字幕内容过大，请尝试其它轨道")
                chunks.append(chunk)
            payload = json.loads(b"".join(chunks))
            if not isinstance(payload, dict):
                raise BilibiliSubtitleError("B站 字幕接口返回格式不正确")
            if payload.get("code", 0) != 0:
                raise BilibiliSubtitleError(f"B站 字幕接口返回错误码 {payload['code']}")
            return payload
        except BilibiliSubtitleError:
            raise
        except (curl_requests.RequestsError, ValueError) as exc:
            raise BilibiliSubtitleError(f"B站 字幕接口暂时不可用：{exc}") from exc
        finally:
            if response is not None:
                response.close()
    raise BilibiliSubtitleError("B站 字幕接口重定向次数过多")


def _cookie_header() -> str | None:
    """公开接口优先匿名；只有主动配置 Cookie 才作为兼容补充。"""
    return (settings.bilibili_cookie or "").strip() or None


def _video_identity(url: str, *, info: dict[str, Any] | None = None) -> tuple[str, int]:
    parsed = urlparse(url)
    match = re.search(r"/video/(BV[0-9A-Za-z]{10})(?:/|$)", parsed.path)
    bvid = (match.group(1) if match else None) or (info or {}).get("id")
    if not isinstance(bvid, str) or not _BVID_RE.fullmatch(bvid):
        raise BilibiliSubtitleError("无法确定 B站 视频 BV 号")
    raw_page = parse_qs(parsed.query).get("p", ["1"])[0]
    try:
        page = int(raw_page)
    except (TypeError, ValueError) as exc:
        raise BilibiliSubtitleError("视频分 P 编号不正确") from exc
    if page < 1 or page > 10000:
        raise BilibiliSubtitleError("视频分 P 编号不正确")
    return bvid, page


def list_tracks(url: str, *, info: dict[str, Any] | None = None) -> list[BilibiliTrack]:
    """获取当前分 P 的字幕轨道；空列表仅表示公开接口确实未列出轨道。"""
    if not is_bilibili_url(url):
        return []
    bvid, page = _video_identity(url, info=info)
    headers = dict(_HEADERS)
    headers["Referer"] = f"https://www.bilibili.com/video/{bvid}/"
    cookie = _cookie_header()
    if cookie:
        headers["Cookie"] = cookie

    with curl_requests.Session(headers=headers) as client:
        view = _request_json(client, "https://api.bilibili.com/x/web-interface/view", params={"bvid": bvid})
        data = view.get("data") or {}
        if not isinstance(data, dict):
            raise BilibiliSubtitleError("B站 视频信息格式不正确")
        pages = data.get("pages") or []
        if pages and page > len(pages):
            raise BilibiliSubtitleError("视频没有指定的分 P")
        cid = (pages[page - 1].get("cid") if pages else data.get("cid"))
        aid = data.get("aid")
        if not isinstance(aid, int) or not isinstance(cid, int):
            raise BilibiliSubtitleError("无法取得 B站 视频的字幕索引")
        dm = _request_json(client, "https://api.bilibili.com/x/v2/dm/view",
                           params={"aid": aid, "oid": cid, "type": 1})
        subtitle = (dm.get("data") or {}).get("subtitle") or {}
        entries = subtitle.get("subtitles") or []
        if not isinstance(entries, list):
            raise BilibiliSubtitleError("B站 字幕轨道格式不正确")
        tracks: list[BilibiliTrack] = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            language = entry.get("lan")
            raw_url = entry.get("subtitle_url")
            if not isinstance(language, str) or not isinstance(raw_url, str):
                continue
            sub_url = "https:" + raw_url if raw_url.startswith("//") else raw_url
            if sub_url.startswith("http://"):
                sub_url = "https://" + sub_url[len("http://"):]
            if not _trusted_subtitle_url(sub_url):
                logger.warning("跳过不可信的 B站 字幕地址 language=%s", language)
                continue
            tracks.append(BilibiliTrack(
                language=language,
                name=str(entry.get("lan_doc") or language),
                is_auto=language.lower().startswith("ai-") or bool(entry.get("ai_type")),
                url=sub_url,
                title=str(data.get("title") or "未命名视频"),
            ))
        return tracks


def fetch_subtitle(track: BilibiliTrack, url: str) -> BilibiliSubtitle:
    """解析平台原始 JSON 时间段，正文为空时明确报错而非伪装成有字幕。"""
    headers = _headers_for_video(url)
    with curl_requests.Session(headers=headers) as client:
        payload = _request_json(client, track.url, subtitle=True)
    body = payload.get("body")
    if not isinstance(body, list):
        raise BilibiliSubtitleError("B站 字幕正文格式不正确")
    cues: list[Cue] = []
    for item in body:
        if not isinstance(item, dict):
            continue
        text = item.get("content")
        if not isinstance(text, str) or not text.strip():
            continue
        try:
            start, end = float(item.get("from")), float(item.get("to"))
        except (ValueError, TypeError):
            continue
        if not (0 <= start <= end <= 24 * 60 * 60):
            continue
        cues.append(Cue(start=start, end=end, text=text.strip()))
    if not cues:
        raise BilibiliSubtitleError("B站 字幕轨道存在，但正文为空")
    cues.sort(key=lambda cue: cue.start)
    return BilibiliSubtitle(track=track, cues=cues)


def _headers_for_video(url: str) -> dict[str, str]:
    # CDN 收到的是短期签名字幕 URL，B站 登录 Cookie 只能发给 api.bilibili.com。
    # 即使 CDN 域名属于可信 B站资产，也不应把登录凭据额外发送过去。
    headers = dict(_HEADERS)
    if is_bilibili_url(url):
        headers["Referer"] = url
    return headers


def format_cues(cues: list[Cue], fmt: str) -> str:
    """用同一组时间段导出 VTT／SRT，避免 yt-dlp 格式偏好与真实文件后缀不一致。"""
    if fmt not in ("vtt", "srt"):
        raise ValueError("字幕格式只支持 vtt 或 srt")

    def stamp(seconds: float) -> str:
        millis = round(seconds * 1000)
        hour, remainder = divmod(millis, 3_600_000)
        minute, remainder = divmod(remainder, 60_000)
        second, milli = divmod(remainder, 1_000)
        sep = "." if fmt == "vtt" else ","
        return f"{hour:02d}:{minute:02d}:{second:02d}{sep}{milli:03d}"

    blocks = []
    for index, cue in enumerate(cues, 1):
        prefix = f"{index}\n" if fmt == "srt" else ""
        blocks.append(f"{prefix}{stamp(cue.start)} --> {stamp(cue.end)}\n{cue.text}")
    if not blocks:
        return "WEBVTT\n" if fmt == "vtt" else "\n"
    return ("WEBVTT\n\n" if fmt == "vtt" else "") + "\n\n".join(blocks) + "\n"
