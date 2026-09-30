"""应用配置。

所有可调参数集中在此，通过环境变量或 .env 文件覆盖。
配置项说明见 `docs/开发文档.md` 第二部分「配置项」。
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# 项目根目录（backend/ 的上一级）
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """应用设置。字段名即环境变量名（大小写不敏感）。

    例外：`dashscope_api_key` 用 `VIDGRAB_` 前缀的专用变量名，不读通用的
    `DASHSCOPE_API_KEY`，原因见该字段的注释。
    """

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- 基本信息 ---
    app_name: str = "VidGrab"
    version: str = "0.1.0"

    # --- 路径 ---
    # 下载产物目录。相对路径时基于项目根目录解析。
    download_dir: Path = PROJECT_ROOT / "downloads"
    # 前端构建产物目录，存在时由 FastAPI 托管（单端口生产模式）
    frontend_dist: Path = PROJECT_ROOT / "frontend" / "dist"

    # --- 下载行为 ---
    # 并发下载数。yt-dlp 同步阻塞，靠线程池并发，默认 2 避免占满带宽。
    max_concurrent_downloads: int = 2
    # 解析超时（秒）。抖音走无头浏览器取流，冷启动约 10-15 秒，因此留出更宽裕的预算。
    parse_timeout: int = 45
    # 任务与文件保留时长（小时），用于清理过期任务
    job_ttl_hours: int = 24
    # 单个视频最大时长限制（秒），0 表示不限制
    max_video_duration: int = 0

    # --- 平台兼容 ---
    # 未显式配置时优先读取本机 Chrome 的抖音会话 Cookie；抖音网页接口会校验新鲜会话。
    douyin_cookie_browser: Optional[str] = "chrome"
    douyin_cookie_file: Optional[Path] = None
    # 也支持直接填写浏览器导出的 Cookie 请求头，适合浏览器配置未被 yt-dlp 识别的情况。
    douyin_cookie: Optional[str] = None

    # B站的 CC 字幕与 AI 字幕接口要求登录态，匿名请求只能拿到弹幕（danmaku）轨道。
    # yt-dlp 未登录时给出的原文提示：Subtitles are only available when logged in.
    # 因此这里的 Cookie 是「AI 视频总结」在 B站 可用的前提。
    bilibili_cookie_browser: Optional[str] = None
    bilibili_cookie_file: Optional[Path] = None
    # 最简用法：在 .env 中填 BILIBILI_COOKIE=SESSDATA=<值>
    bilibili_cookie: Optional[str] = None

    # --- AI 视频总结 ---
    # 总结结果目录。与下载产物分开放，便于独立清理与统计。
    summaries_dir: Path = PROJECT_ROOT / "summaries"
    # 阿里云百炼（DashScope）API Key。未配置时总结接口返回可读中文提示，而不是抛 500。
    #
    # 刻意用 VIDGRAB_ 前缀的专用变量名，而不是通用的 DASHSCOPE_API_KEY：
    # 本机曾出现系统级（Machine）环境变量 DASHSCOPE_API_KEY 被别的工具占用的情形，
    # 而环境变量的优先级**高于** .env，会导致「明明写进了 .env 却不生效」这种极难排查的问题。
    # 改用专用名字后，本应用的密钥只认 .env（或显式设置 VIDGRAB_DASHSCOPE_API_KEY）。
    dashscope_api_key: Optional[str] = Field(
        default=None,
        validation_alias="VIDGRAB_DASHSCOPE_API_KEY",
    )
    # OpenAI 兼容端点。百炼已推出业务空间专属域名，但旧域名仍可用且无需 WorkspaceId，
    # 因此默认走旧域名；需要专属域名时用环境变量覆盖即可。
    llm_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    llm_model: str = "qwen3.8-flash"
    # 单次总结的总超时（秒）。长视频字幕体量大，生成耗时长，比解析留出更宽裕的预算。
    llm_timeout: int = 300
    # 送入模型的最大字幕字符数。超出时截断并在结果里标记，避免超出上下文窗口。
    summary_max_chars: int = 60000

    # --- 公网部署开关 ---
    # 打开后会启用限流与免费额度检查。本期未实现限流逻辑，仅预留。
    public_deploy: bool = False
    free_daily_quota: int = 3
    # 公网部署时的 CORS 白名单
    cors_origins: list[str] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ]

    # --- 日志 ---
    log_level: str = "INFO"

    @property
    def is_debug(self) -> bool:
        return not self.public_deploy


settings = Settings()

# 确保下载目录存在
settings.download_dir.mkdir(parents=True, exist_ok=True)

# 确保总结结果目录存在
settings.summaries_dir.mkdir(parents=True, exist_ok=True)
