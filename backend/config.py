"""应用配置。

所有可调参数集中在此，通过环境变量或 .env 文件覆盖。
配置项说明见 `docs/开发文档.md` 第二部分「配置项」。
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

# 项目根目录（backend/ 的上一级）
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """应用设置。字段名即环境变量名（大小写不敏感）。"""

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
