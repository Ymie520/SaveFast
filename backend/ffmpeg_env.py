"""ffmpeg / ffprobe 二进制引导与校验。

为什么需要这个模块
------------------
yt-dlp 在音视频合并、转码、元数据提取时依赖 ffmpeg，并且**同时需要 ffprobe**。
见 yt_dlp/postprocessor/ffmpeg.py：

    if not self.probe_available and not self.available:
        raise PostProcessingError('ffprobe and ffmpeg not found...')

因此流行的 imageio-ffmpeg（只有 ffmpeg.exe，缺 ffprobe.exe）不可用。
本模块用 static-ffmpeg 获取两个二进制的绝对路径，并缓存校验结果。

解析优先级
----------
1. 环境变量 VIDGRAB_FFMPEG_DIR / FFMPEG_DIR 指定的目录（便于用户自带 ffmpeg）
2. 系统 PATH 中同时存在 ffmpeg 与 ffprobe
3. static-ffmpeg 从 GitHub 下载并缓存（首次约 100MB）

细节见 `docs/开发文档.md` 第四部分第 3 条。
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

_EXE_SUFFIX = ".exe" if sys.platform == "win32" else ""


@dataclass(frozen=True)
class FFmpegInfo:
    """ffmpeg 工具链状态。"""

    ffmpeg: Optional[str] = None
    ffprobe: Optional[str] = None
    source: str = "none"
    error: Optional[str] = None

    @property
    def available(self) -> bool:
        """两个二进制都可用才算就绪。缺 ffprobe 会导致 yt-dlp 合并失败。"""
        return bool(self.ffmpeg and self.ffprobe)

    def as_dict(self) -> dict:
        return {
            "ffmpeg": self.ffmpeg,
            "ffprobe": self.ffprobe,
            "source": self.source,
            "available": self.available,
            "error": self.error,
        }


# 模块级缓存：引导一次即可，避免重复下载与子进程校验
_cached: Optional[FFmpegInfo] = None


def _verify(exe: str) -> bool:
    """实际执行 -version，确认二进制可运行（而不仅是文件存在）。"""
    try:
        result = subprocess.run(
            [exe, "-version"],
            capture_output=True,
            timeout=15,
            check=False,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("验证 %s 失败: %s", exe, exc)
        return False


def _from_dir(directory: str | Path, source: str) -> Optional[FFmpegInfo]:
    """从指定目录查找两个二进制并校验。"""
    base = Path(directory)
    if not base.is_dir():
        return None

    ffmpeg = base / f"ffmpeg{_EXE_SUFFIX}"
    ffprobe = base / f"ffprobe{_EXE_SUFFIX}"
    if not (ffmpeg.is_file() and ffprobe.is_file()):
        # 有些发行版把二进制放在 bin/ 子目录下
        nested = base / "bin"
        if nested.is_dir():
            ffmpeg = nested / f"ffmpeg{_EXE_SUFFIX}"
            ffprobe = nested / f"ffprobe{_EXE_SUFFIX}"
        if not (ffmpeg.is_file() and ffprobe.is_file()):
            return None

    if _verify(str(ffmpeg)) and _verify(str(ffprobe)):
        return FFmpegInfo(str(ffmpeg), str(ffprobe), source)
    return None


def _from_path() -> Optional[FFmpegInfo]:
    """从系统 PATH 查找。要求两个都存在。"""
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if ffmpeg and ffprobe:
        return FFmpegInfo(ffmpeg, ffprobe, "system-path")
    return None


def _from_static_ffmpeg() -> Optional[FFmpegInfo]:
    """用 static-ffmpeg 下载并缓存两个二进制。

    首次调用会下载约 100MB，因此 setup.ps1 会提前预热。
    """
    try:
        from static_ffmpeg.run import get_or_fetch_platform_executables_else_raise
    except ImportError as exc:
        logger.warning("static-ffmpeg 未安装: %s", exc)
        return None

    try:
        ffmpeg, ffprobe = get_or_fetch_platform_executables_else_raise()
    except Exception as exc:  # noqa: BLE001 - 网络/解压/权限都可能失败
        logger.warning("static-ffmpeg 获取二进制失败: %s", exc)
        return None

    if _verify(ffmpeg) and _verify(ffprobe):
        return FFmpegInfo(ffmpeg, ffprobe, "static-ffmpeg")
    return None


def resolve_ffmpeg(force_refresh: bool = False) -> FFmpegInfo:
    """解析 ffmpeg 工具链路径，结果会缓存。

    Args:
        force_refresh: 忽略缓存强制重新解析。

    Returns:
        FFmpegInfo。即使失败也会返回对象（available 为 False），不抛异常，
        以便 /api/health 能报告具体原因而不是整体 500。
    """
    global _cached
    if _cached is not None and not force_refresh:
        return _cached

    # 1. 环境变量指定的目录（用户自带 ffmpeg 的入口）
    for env_name in ("VIDGRAB_FFMPEG_DIR", "FFMPEG_DIR"):
        custom = os.environ.get(env_name)
        if custom:
            info = _from_dir(custom, f"env:{env_name}")
            if info:
                logger.info("使用环境变量 %s 指定的 ffmpeg: %s", env_name, custom)
                _cached = info
                return info
            logger.warning("环境变量 %s=%s 中未找到可用的 ffmpeg/ffprobe", env_name, custom)

    # 2. 系统 PATH
    info = _from_path()
    if info:
        logger.info("使用系统 PATH 中的 ffmpeg: %s", info.ffmpeg)
        _cached = info
        return info

    # 3. static-ffmpeg 下载缓存
    info = _from_static_ffmpeg()
    if info:
        logger.info("使用 static-ffmpeg 提供的二进制: %s", info.ffmpeg)
        _cached = info
        return info

    error = (
        "未找到可用的 ffmpeg/ffprobe。请运行 scripts/setup.ps1 预下载，"
        "或设置环境变量 VIDGRAB_FFMPEG_DIR 指向包含 ffmpeg 与 ffprobe 的目录。"
    )
    logger.error(error)
    _cached = FFmpegInfo(error=error)
    return _cached


def ffmpeg_location() -> Optional[str]:
    """返回传给 yt-dlp `ffmpeg_location` 参数的值。

    yt-dlp 接受目录或可执行文件路径。这里给目录，让它自行定位两个二进制。
    """
    info = resolve_ffmpeg()
    if not info.available or not info.ffmpeg:
        return None
    return str(Path(info.ffmpeg).parent)


def ensure_ready() -> FFmpegInfo:
    """启动时调用，确保工具链就绪并输出可读日志。"""
    info = resolve_ffmpeg()
    if info.available:
        logger.info("ffmpeg 就绪 [%s] ffmpeg=%s ffprobe=%s", info.source, info.ffmpeg, info.ffprobe)
    else:
        logger.error("ffmpeg 不可用，视频下载与音频提取将失败：%s", info.error)
    return info
