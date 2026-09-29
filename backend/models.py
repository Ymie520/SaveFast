"""Pydantic 数据模型，即 API 契约。字段说明见 `docs/开发文档.md` 第二部分「API 契约」。"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class JobStatus(str, Enum):
    """任务状态机。

    queued -> downloading -> postprocessing -> finished
    任意进行中状态都可能转到 error 或 cancelled
    """

    QUEUED = "queued"
    DOWNLOADING = "downloading"
    POSTPROCESSING = "postprocessing"
    FINISHED = "finished"
    ERROR = "error"
    CANCELLED = "cancelled"


class JobMode(str, Enum):
    """下载交付模式。"""

    # 直接下载：前端立即引导浏览器拉取文件
    DIRECT = "direct"
    # 任务中心：留在后台下载，用户在任务中心查看
    CENTER = "center"


class FormatKind(str, Enum):
    VIDEO = "video"
    AUDIO = "audio"


# --------------------------------------------------------------------------
# 解析
# --------------------------------------------------------------------------


class ParseRequest(BaseModel):
    url: str = Field(..., description="视频链接")

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        # 长度与协议都自己校验，不用 Field 的 min_length：
        # Pydantic 内置约束会抛出英文消息（如 "String should have at least 4
        # characters"），而这里是面向中文用户的产品，报错必须可读。
        v = (v or "").strip()
        if not v:
            raise ValueError("请输入视频链接")
        if len(v) > 2048:
            raise ValueError("链接过长，请确认粘贴的内容是否正确")
        if not v.lower().startswith(("http://", "https://")):
            raise ValueError("请输入以 http:// 或 https:// 开头的链接")
        return v


class FormatOption(BaseModel):
    """归并后的一个清晰度档位（不是 yt-dlp 的原始 format）。"""

    id: str = Field(..., description="传给下载接口的 format_id")
    label: str = Field(..., description="面向用户的档位名称，如 '1080p 高清'")
    ext: str = Field(default="mp4", description="容器格式")
    resolution: Optional[str] = Field(default=None, description="如 1920x1080")
    height: Optional[int] = Field(default=None, description="纵向像素，用于排序")
    filesize: Optional[int] = Field(default=None, description="字节数，可能未知")
    has_video: bool = True
    has_audio: bool = True
    kind: FormatKind = FormatKind.VIDEO
    note: str = Field(default="", description="附加说明，如 '需合并音视频'")


class SubtitleOption(BaseModel):
    """视频可用的字幕轨道，仅描述可用性，不包含字幕正文。"""

    language: str = Field(..., description="语言代码，如 zh-Hans 或 en")
    name: Optional[str] = Field(default=None, description="平台提供的语言名称")
    is_auto: bool = Field(default=False, description="是否为自动生成字幕")
    formats: list[str] = Field(default_factory=list, description="可用格式，如 vtt、srt")


class ParseResponse(BaseModel):
    url: str
    title: str
    thumbnail: Optional[str] = None
    duration: Optional[int] = Field(default=None, description="秒")
    uploader: Optional[str] = None
    platform: str = Field(default="unknown", description="提取器名称，如 bilibili")
    webpage_url: Optional[str] = None
    formats: list[FormatOption] = Field(default_factory=list)
    subtitles: list[SubtitleOption] = Field(default_factory=list)


class SubtitleRequest(BaseModel):
    url: str = Field(..., description="视频链接")
    language: Optional[str] = Field(default=None, description="语言代码，为空时优先选择人工字幕")
    is_auto: bool = Field(default=False, description="是否提取自动生成字幕")
    format: str = Field(default="vtt", description="字幕格式：vtt 或 srt")

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("请输入视频链接")
        if len(v) > 2048:
            raise ValueError("链接过长，请确认粘贴的内容是否正确")
        if not v.lower().startswith(("http://", "https://")):
            raise ValueError("请输入以 http:// 或 https:// 开头的链接")
        return v

    @field_validator("language")
    @classmethod
    def validate_language(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        value = v.strip()
        if not value or len(value) > 50 or any(ch in value for ch in " /\\\\\"'<>[]"):
            raise ValueError("字幕语言代码不正确")
        return value

    @field_validator("format")
    @classmethod
    def validate_format(cls, v: str) -> str:
        value = (v or "").lower().strip()
        if value not in {"vtt", "srt"}:
            raise ValueError("字幕格式只支持 vtt 或 srt")
        return value


class SubtitleResponse(BaseModel):
    url: str
    title: str
    language: str
    is_auto: bool
    format: str
    content: str


# --------------------------------------------------------------------------
# 任务
# --------------------------------------------------------------------------


class JobCreateRequest(BaseModel):
    url: str = Field(..., description="视频链接")
    format_id: Optional[str] = Field(default=None, description="为空则用 best")
    mode: JobMode = JobMode.CENTER
    title: Optional[str] = Field(default=None, description="解析时已知的标题，避免重复解析")
    thumbnail: Optional[str] = None
    platform: Optional[str] = None
    format_label: Optional[str] = None

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        # 同 ParseRequest：不用 Field 的长度约束，避免英文报错透给用户
        v = (v or "").strip()
        if not v:
            raise ValueError("请输入视频链接")
        if len(v) > 2048:
            raise ValueError("链接过长，请确认粘贴的内容是否正确")
        if not v.lower().startswith(("http://", "https://")):
            raise ValueError("请输入以 http:// 或 https:// 开头的链接")
        return v


class JobDetail(BaseModel):
    """任务的完整状态。同时用于列表与详情接口。"""

    id: str
    url: str
    title: str = "解析中…"
    thumbnail: Optional[str] = None
    platform: Optional[str] = None
    format_id: Optional[str] = None
    format_label: Optional[str] = None
    mode: JobMode = JobMode.CENTER

    status: JobStatus = JobStatus.QUEUED
    # 百分比 0-100；total_bytes 未知时为 None，前端应显示不确定进度
    progress: Optional[float] = None
    downloaded_bytes: int = 0
    total_bytes: Optional[int] = None
    # 字节/秒
    speed: Optional[float] = None
    # 预计剩余秒数
    eta: Optional[int] = None
    elapsed: Optional[float] = None

    filename: Optional[str] = None
    filesize: Optional[int] = None
    error: Optional[str] = None

    # 合并下载时会有多路流（视频流 + 音频流），进度逐路从 0 到 100。
    # 这两个字段让前端能显示"正在下载视频流/音频流"，而不是让用户
    # 看到进度条莫名重置。见 `docs/开发文档.md` 第四部分第 14 条。
    stream_index: int = 1
    phase: Optional[str] = None

    created_at: datetime
    updated_at: datetime


class JobCreateResponse(BaseModel):
    job_id: str


class HealthResponse(BaseModel):
    status: str
    version: str
    ffmpeg: dict
    available: bool


class ActionResponse(BaseModel):
    ok: bool = True
    message: Optional[str] = None
