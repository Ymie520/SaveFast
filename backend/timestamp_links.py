"""时间点跳转链接。

与前端 `frontend/src/lib/timestamp.ts` 的 `buildTimestampUrl` 保持同一口径：
只有平台公开支持 URL 参数定位时才生成链接，其它平台返回 None，
调用方据此输出纯文本时间而不是一个点不动的假链接。

支持范围：
- YouTube：`t=<秒数>s`
- B站：`t=<秒数>`
"""

from __future__ import annotations

from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# 域名按「根域名本身或其子域名」精确匹配，避免 fakeyoutube.com 这类域名被误判
_YOUTUBE_ROOTS = ("youtube.com", "youtu.be")
_BILIBILI_ROOTS = ("bilibili.com", "b23.tv")


def _matches(host: str, roots: tuple[str, ...]) -> bool:
    return any(host == root or host.endswith("." + root) for root in roots)


def build_timestamp_url(raw_url: str, seconds: float) -> Optional[str]:
    """构造可跳转到指定秒数的链接；平台不支持时返回 None。"""
    target = max(0, int(seconds))
    try:
        parts = urlsplit(raw_url)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None

    host = parts.hostname.lower()
    if _matches(host, _YOUTUBE_ROOTS):
        value = f"{target}s"
    elif _matches(host, _BILIBILI_ROOTS):
        value = str(target)
    else:
        return None

    # 保留原有参数（如 B站的 ?p=2、YouTube 的 ?v=xxx），只覆盖 t
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "t"]
    query.append(("t", value))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
