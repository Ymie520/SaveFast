"""Pydantic 数据模型，即 API 契约。字段说明见 `README.md`中的相关说明API 契约」。"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional
import re

from pydantic import BaseModel, Field, field_validator


class JobStatus(str, Enum):
    """任务状态机。

    下载任务：queued -> downloading -> postprocessing -> finished
    总结任务：queued -> fetching_subtitle -> summarizing -> finished
    任意进行中状态都可能转到 error 或 cancelled
    """

    QUEUED = "queued"
    DOWNLOADING = "downloading"
    POSTPROCESSING = "postprocessing"
    FINISHED = "finished"
    ERROR = "error"
    CANCELLED = "cancelled"
    # 总结任务专用：正在取字幕
    FETCHING_SUBTITLE = "fetching_subtitle"
    # 总结任务专用：正在调用模型
    SUMMARIZING = "summarizing"


class JobKind(str, Enum):
    """任务类型。下载与总结共用同一套任务引擎，靠这个字段区分调度分支。"""

    DOWNLOAD = "download"
    SUMMARY = "summary"


class JobMode(str, Enum):
    """下载交付模式。"""

    # 直接下载：前端立即引导浏览器拉取文件
    DIRECT = "direct"
    # 任务中心：留在后台下载，用户在任务中心查看
    CENTER = "center"


class FormatKind(str, Enum):
    VIDEO = "video"
    AUDIO = "audio"


def clean_language(value: Optional[str]) -> Optional[str]:
    """校验并清理字幕语言代码。

    解析、字幕提取、AI 总结三处共用同一套规则：语言代码会直接拼进 yt-dlp 的
    参数，必须限制字符集，不能把任意字符串透传下去。
    """
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 50 or any(ch in cleaned for ch in " /\\\"'<>[]"):
        raise ValueError("字幕语言代码不正确")
    return cleaned


# --------------------------------------------------------------------------
# 账号认证
# --------------------------------------------------------------------------


class RegisterRequest(BaseModel):
    username: str = Field(..., description="用户名")
    email: str = Field(..., description="邮箱地址")
    password: str = Field(..., description="密码")
    password_confirm: str = Field(..., description="确认密码")

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        value = (v or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{3,24}", value):
            raise ValueError("用户名需为 3-24 位英文字母、数字、下划线或短横线")
        return value.lower()

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        value = (v or "").strip().lower()
        if not value or len(value) > 320 or any(ch.isspace() for ch in value) or value.count("@") != 1:
            raise ValueError("请输入有效的邮箱地址")
        local, domain = value.split("@", 1)
        if not local or not domain or "." not in domain:
            raise ValueError("请输入有效的邮箱地址")
        return value

    @field_validator("password", "password_confirm")
    @classmethod
    def validate_password(cls, v: str) -> str:
        value = v or ""
        if len(value) < 8:
            raise ValueError("密码至少需要 8 个字符")
        if len(value) > 128:
            raise ValueError("密码不能超过 128 个字符")
        return value


class LoginRequest(BaseModel):
    identifier: str = Field(..., description="用户名或邮箱")
    password: str = Field(..., description="密码")

    @field_validator("identifier")
    @classmethod
    def normalize_identifier(cls, v: str) -> str:
        value = (v or "").strip().lower()
        if not value or len(value) > 320 or any(ch.isspace() for ch in value):
            raise ValueError("请输入用户名或邮箱")
        if "@" in value:
            if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
                raise ValueError("请输入有效的邮箱地址")
        elif not re.fullmatch(r"[A-Za-z0-9_-]{3,24}", value):
            raise ValueError("用户名格式不正确")
        return value


class VerifyEmailRequest(BaseModel):
    token: str = Field(..., description="邮箱验证令牌")

    @field_validator("token")
    @classmethod
    def validate_token(cls, v: str) -> str:
        value = (v or "").strip()
        if len(value) < 20:
            raise ValueError("邮箱验证链接无效或已过期")
        return value


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., description="注册邮箱")

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        value = (v or "").strip().lower()
        if not value or len(value) > 320 or value.count("@") != 1:
            raise ValueError("请输入有效的邮箱地址")
        return value


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., description="密码重置令牌")
    password: str = Field(..., description="新密码")
    password_confirm: str = Field(..., description="确认新密码")

    @field_validator("token")
    @classmethod
    def validate_token(cls, v: str) -> str:
        value = (v or "").strip()
        if len(value) < 20:
            raise ValueError("密码重置链接无效或已过期")
        return value

    @field_validator("password", "password_confirm")
    @classmethod
    def validate_password(cls, v: str) -> str:
        value = v or ""
        if len(value) < 8:
            raise ValueError("密码至少需要 8 个字符")
        if len(value) > 128:
            raise ValueError("密码不能超过 128 个字符")
        return value


class PublicUser(BaseModel):
    id: str
    username: str
    email: str
    role: str = "user"
    email_verified: bool
    created_at: str


class CurrentUserResponse(BaseModel):
    user: PublicUser


class AuthMessageResponse(BaseModel):
    message: str


# --------------------------------------------------------------------------
# 会员支付与权益
# --------------------------------------------------------------------------


class CheckoutRequest(BaseModel):
    plan: str = Field(..., description="会员方案：plus 或 pro")
    checkout_attempt_id: str = Field(..., description="前端生成的一次支付尝试 ID")

    @field_validator("plan")
    @classmethod
    def validate_plan(cls, v: str) -> str:
        value = (v or "").strip().lower()
        if value not in {"plus", "pro"}:
            raise ValueError("会员方案只支持 Plus 或 Pro")
        return value

    @field_validator("checkout_attempt_id")
    @classmethod
    def validate_attempt_id(cls, v: str) -> str:
        value = (v or "").strip()
        if len(value) < 16 or len(value) > 100 or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for ch in value):
            raise ValueError("支付尝试标识不正确")
        return value


class CheckoutResponse(BaseModel):
    checkout_url: str
    purchase_id: str


class PlanInfo(BaseModel):
    id: str
    name: str
    amount: int
    currency: str
    membership_days: int
    daily_limits: dict[str, int]
    available: bool


class UsageItem(BaseModel):
    used: int
    reserved: int
    limit: int
    remaining: int


class EntitlementResponse(BaseModel):
    plan: str
    starts_at: str
    expires_at: Optional[str] = None
    usage_date: str
    usage: dict[str, UsageItem]


class BillingMeResponse(BaseModel):
    entitlement: EntitlementResponse
    purchases: list[dict[str, object]] = Field(default_factory=list)


class AdminSessionResponse(BaseModel):
    id: str
    username: str
    email: str
    role: str
    email_verified: bool
    last_login_at: Optional[str] = None
    active_session_count: int
    latest_session_at: Optional[str] = None


class AdminUserResponse(BaseModel):
    id: str
    username: str
    email: str
    role: str
    email_verified: bool
    disabled_at: Optional[str] = None
    password_reset_required: bool = False
    created_at: str
    last_login_at: Optional[str] = None
    entitlement: EntitlementResponse
    purchases: list[dict[str, object]] = Field(default_factory=list)


class AdminOverviewResponse(BaseModel):
    users: list[AdminUserResponse] = Field(default_factory=list)
    active_sessions: list[AdminSessionResponse] = Field(default_factory=list)


class BillingStatusResponse(BaseModel):
    purchase_id: Optional[str] = None
    status: str
    entitlement: Optional[EntitlementResponse] = None


# --------------------------------------------------------------------------
# 解析
# --------------------------------------------------------------------------


class ParseRequest(BaseModel):
    url: str = Field(..., description="视频链接")
    request_key: Optional[str] = Field(default=None, description="本次解析请求的幂等标识")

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
        return clean_language(v)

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
# AI 视频总结
# --------------------------------------------------------------------------


class SummaryRequest(BaseModel):
    """创建总结任务的请求。

    title/thumbnail/platform/duration/uploader 等元数据来自解析结果，带上它们
    可以让后台线程直接开始取字幕，不必再解析一次平台。
    """

    url: str = Field(..., description="视频链接")
    language: Optional[str] = Field(default=None, description="字幕语言，为空时按优先级自动选择")
    is_auto: bool = Field(default=False, description="是否使用自动生成字幕")
    title: Optional[str] = None
    thumbnail: Optional[str] = None
    platform: Optional[str] = None
    duration: Optional[int] = None
    uploader: Optional[str] = None
    webpage_url: Optional[str] = None
    request_key: Optional[str] = Field(default=None, description="本次总结请求的幂等标识")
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
        return clean_language(v)


class SummaryChapter(BaseModel):
    """总结里的一章。

    时间是本地依据字幕时间表算出来的，不是模型给的——模型只负责挑选「从第几段
    开始新一章」，因此这里的时间一定落在视频真实时长内。
    """

    title: str
    start: float = Field(..., description="章节起始秒数")
    end: float = Field(..., description="章节结束秒数")
    points: list[str] = Field(default_factory=list, description="该章要点")


class SummarySegment(BaseModel):
    """字幕对照用的语义段。"""

    start: float
    end: float
    text: str


class SubtitleDocument(BaseModel):
    """总结尚未完成时即可读取的完整字幕，不受模型输入字符上限影响。"""

    segments: list[SummarySegment] = Field(default_factory=list)
    language: str = ""
    is_auto: bool = False


class SummaryResult(BaseModel):
    """一次总结的完整产物。"""

    tldr: str = Field(default="", description="一句话结论")
    overview: str = Field(default="", description="结构化摘要正文")
    tags: list[str] = Field(default_factory=list, description="主题标签")
    chapters: list[SummaryChapter] = Field(default_factory=list)
    segments: list[SummarySegment] = Field(default_factory=list, description="字幕对照")
    subtitle_language: str = ""
    subtitle_is_auto: bool = False
    model: str = ""
    # 字幕超出预算被截断时为真。界面必须如实提示，不能让用户以为总结覆盖了全片。
    truncated: bool = False
    # 结构化解析失败时的原始模型输出，用于兜底展示与排查
    raw_output: Optional[str] = None


# --------------------------------------------------------------------------
# AI 问答
# --------------------------------------------------------------------------

# 单条提问的字数上限。问答走同步流式接口，超长问题除了刷额度没有别的作用。
QA_MAX_QUESTION_CHARS = 500
# 单条历史消息的字数上限（助手回复通常更长，因此比提问宽松）
QA_MAX_MESSAGE_CHARS = 4000
# 最多接受的历史消息条数。超出时保留最近的，而不是直接报错。
QA_MAX_HISTORY = 20


class QAMessage(BaseModel):
    """一轮问答消息。

    role 只允许 user / assistant：system 提示由服务端拼装，不接受外部传入，
    否则使用者可以用一条 system 消息把「只依据字幕作答」的约束顶掉。
    """

    role: str = Field(..., description="user 或 assistant")
    content: str = Field(..., description="消息正文")

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str) -> str:
        value = (v or "").strip().lower()
        if value not in {"user", "assistant"}:
            raise ValueError("消息角色只支持 user 或 assistant")
        return value

    @field_validator("content")
    @classmethod
    def validate_content(cls, v: str) -> str:
        text = (v or "").strip()
        if not text:
            raise ValueError("消息内容不能为空")
        if len(text) > QA_MAX_MESSAGE_CHARS:
            raise ValueError(f"单条消息不能超过 {QA_MAX_MESSAGE_CHARS} 字")
        return text


class QARequest(BaseModel):
    """一次提问。历史由前端回传，服务端不存中间态。"""

    question: str = Field(..., description="用户提问")
    request_key: Optional[str] = Field(default=None, description="本次提问的幂等标识")
    history: list[QAMessage] = Field(
        default_factory=list,
        description="此前的对话，按时间正序。超出条数上限时只保留最近的",
    )

    @field_validator("question")
    @classmethod
    def validate_question(cls, v: str) -> str:
        text = (v or "").strip()
        if not text:
            raise ValueError("请输入你的问题")
        if len(text) > QA_MAX_QUESTION_CHARS:
            raise ValueError(f"问题太长，请控制在 {QA_MAX_QUESTION_CHARS} 字以内")
        return text

    @field_validator("history")
    @classmethod
    def trim_history(cls, v: list[QAMessage]) -> list[QAMessage]:
        # 静默保留最近的若干条：用户连续追问几十轮时，宁可能答不上最早的问题，
        # 也不要因为携带了过多历史而超出上下文预算。
        return v[-QA_MAX_HISTORY:]


# --------------------------------------------------------------------------
# 思维导图
# --------------------------------------------------------------------------


class MindmapNode(BaseModel):
    """导图节点。层级由模型给出，深度与服务端都做了限制。"""

    title: str
    detail: str = Field(default="", description="一句话说明，可为空")
    children: list["MindmapNode"] = Field(default_factory=list)


# 自引用模型必须显式重建，否则 pydantic 在实例化子节点时会报未解析的引用
MindmapNode.model_rebuild()


class MindmapResult(BaseModel):
    """一棵思维导图。按需生成并缓存到任务目录的 mindmap.json。"""

    root: MindmapNode
    model: str = ""
    generated_at: Optional[datetime] = None
    # 生成时的字幕语言，用于在界面上说明导图基于哪条轨道
    subtitle_language: str = ""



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
    # 内嵌字幕：指定要把哪一条字幕轨嵌进下载的视频里。为空表示不内嵌。
    # 语言码会直接拼进 yt-dlp 参数，必须走 clean_language 校验。
    subtitle_language: Optional[str] = Field(
        default=None, description="要内嵌的字幕语言码，为空表示不内嵌字幕"
    )
    subtitle_is_auto: bool = Field(
        default=False, description="该字幕轨道是否为平台自动生成"
    )
    request_key: Optional[str] = Field(default=None, description="本次下载创建请求的幂等标识")

    @field_validator("subtitle_language")
    @classmethod
    def validate_subtitle_language(cls, v: Optional[str]) -> Optional[str]:
        return clean_language(v)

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
    # 任务类型。下载任务与总结任务共用同一张列表，前端按此区分展示与跳转。
    kind: JobKind = JobKind.DOWNLOAD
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
    # 看到进度条莫名重置。见 `README.md`中的相关约束 14 条。
    stream_index: int = 1
    phase: Optional[str] = None

    # 内嵌字幕的三元组。subtitle_language 为空表示这个任务不带字幕；
    # subtitle_embedded 只在下载真正完成后才为真，因为平台可能没有返回
    # 这条轨道（限流、需要登录态等），此时任务仍然成功，只是没有字幕。
    subtitle_language: Optional[str] = None
    subtitle_is_auto: bool = False
    subtitle_embedded: bool = False

    # 总结任务的细阶段（如「正在取字幕」）。下载任务不使用，保持 None。
    stage: Optional[str] = None
    # 总结生成中的原始增量，仅用于临时预览；最终结构化结果由 /summary 返回。
    summary_preview: Optional[str] = None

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
