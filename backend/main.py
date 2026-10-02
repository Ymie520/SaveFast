"""FastAPI 应用入口。

职责：
1. 注册 API 路由（/api 前缀）
2. 开发期 CORS 白名单
3. 生产期托管前端构建产物，并做 SPA fallback
4. 启动时引导 ffmpeg 与任务注册表，关闭时清理资源

启动：uvicorn backend.main:app --reload --port 8000
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .ffmpeg_env import ensure_ready, resolve_ffmpeg
from .jobs import registry
from .models import HealthResponse
from .routers import jobs as jobs_router
from .routers import parse as parse_router
from .routers import summaries as summaries_router
from .routers import auth as auth_router
from .routers import billing as billing_router
from .routers import admin as admin_router

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def _periodic_cleanup() -> None:
    """后台定时清理过期任务。每小时执行一次。"""
    while True:
        try:
            await asyncio.sleep(3600)
            await asyncio.to_thread(registry.cleanup_expired)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - 清理失败不应影响主服务
            logger.exception("清理过期任务时出错")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动与关闭钩子。"""
    logger.info("%s v%s 启动中…", settings.app_name, settings.version)

    # ffmpeg 引导需要下载（首次约 100MB），放到线程里避免阻塞事件循环
    info = await asyncio.to_thread(ensure_ready)
    if not info.available:
        logger.error("=" * 70)
        logger.error("ffmpeg 工具链不可用，视频下载与音频提取将失败。")
        logger.error("请运行：powershell -ExecutionPolicy Bypass -File scripts/setup.ps1")
        logger.error("=" * 70)

    # 初始化账号、会话和认证令牌数据库；任务产物仍由任务注册表单独管理。
    from .database import cleanup_expired_auth_data, init_db

    init_db()
    cleanup_expired_auth_data()
    registry.startup()
    cleanup_task = asyncio.create_task(_periodic_cleanup())

    logger.info("服务就绪：http://127.0.0.1:8000  (API 文档 /docs)")

    try:
        yield
    finally:
        cleanup_task.cancel()
        try:
            await cleanup_task
        except asyncio.CancelledError:
            pass
        registry.shutdown()
        logger.info("服务已关闭")


app = FastAPI(
    title=f"{settings.app_name} API",
    version=settings.version,
    description="基于 yt-dlp 的跨平台视频下载服务",
    lifespan=lifespan,
)

# 开发期跨域：前端 Vite dev server 直连后端时使用。
# 生产模式下前端由本服务托管，同源，不受影响。
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "Content-Length", "Accept-Ranges"],
)


@app.get("/api/health", response_model=HealthResponse, tags=["system"], summary="健康检查")
async def health() -> HealthResponse:
    """返回服务与 ffmpeg 工具链状态，用于快速定位环境问题。"""
    info = resolve_ffmpeg()
    return HealthResponse(
        status="ok",
        version=settings.version,
        ffmpeg=info.as_dict(),
        available=info.available,
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """把 Pydantic 的校验错误统一成单条中文提示。

    默认响应是 [{"loc": [...], "msg": "Value error, 请输入…"}] 这样的数组，
    前端需要拼接 loc 路径才能理解，且 msg 会带上 "Value error, " 前缀。
    这里只取第一条错误并剥掉前缀，返回结构保持与其它错误一致的 {"detail": "..."}。

    注：字段校验器抛出的 ValueError 会被 Pydantic 包成
    "Value error, <原始消息>"，因此用 removeprefix 而不是切分。
    """
    detail: object = "请求参数有误"
    errors = exc.errors()
    if errors:
        first = errors[0]
        message = str(first.get("msg") or "").strip()
        message = message.removeprefix("Value error, ").strip()
        # 兜底：内置约束（如缺字段）的消息仍是英文，转成可读中文
        if message and all(ord(ch) < 128 for ch in message):
            fallback = {
                "Field required": "缺少必填参数",
                "Input should be a valid string": "参数格式不正确",
            }
            message = fallback.get(message, "请求参数有误")
        detail = message or "请求参数有误"

    logger.warning("请求校验失败 path=%s detail=%s", request.url.path, detail)
    return JSONResponse(status_code=422, content={"detail": detail})


# API 路由统一挂 /api 前缀
app.include_router(parse_router.router, prefix="/api")
app.include_router(jobs_router.router, prefix="/api")
app.include_router(summaries_router.router, prefix="/api")
app.include_router(auth_router.router, prefix="/api")
app.include_router(billing_router.router, prefix="/api")
app.include_router(admin_router.router, prefix="/api")


# --------------------------------------------------------------------------
# 前端静态托管
# --------------------------------------------------------------------------

_dist: Path = settings.frontend_dist


def _private_headers(full_path: str) -> dict[str, str] | None:
    """给用户私有页面附加 noindex 响应头。

    `/summary/<任务ID>` 的内容取决于具体任务，属于私有数据，不应该被搜索引擎收录。
    预渲染出来的 `dist/summary/index.html` 已经带 noindex meta，这里再加一层响应头，
    是为了覆盖「直接访问某个具体任务地址」这种情况。

    返回 None 表示普通页面，不加任何额外响应头。
    """
    if full_path == "summary" or full_path.startswith("summary/"):
        return {"X-Robots-Tag": "noindex, nofollow"}
    return None


if _dist.is_dir():
    # 静态资源（js/css/图片）走 StaticFiles，带缓存头
    app.mount(
        "/assets",
        StaticFiles(directory=_dist / "assets") if (_dist / "assets").is_dir() else StaticFiles(directory=_dist),
        name="assets",
    )

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str, request: Request):
        """SPA fallback：非 /api 路径统一返回对应页面的 HTML，交给前端路由处理。

        构建期预渲染会为每个静态路由生成 `<路由>/index.html`
        （见 `frontend/scripts/prerender.mjs`），因此这里优先返回
        与路径对应的那份 HTML，保证搜索引擎拿到的是该页面专属的 TDK 与正文。
        预渲染产物不存在时（例如尚未重构的旧构建）才退回根 index.html。
        """
        # 未匹配的 /api 请求应返回 JSON 404，而不是 index.html
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "接口不存在"}, status_code=404)

        # 1. 命中真实文件（favicon.ico、robots.txt、sitemap.xml、og-cover.png 等）
        candidate = _dist / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)

        # 2. 命中目录，返回该目录下的 index.html（/features -> dist/features/index.html）
        if full_path and candidate.is_dir():
            directory_index = candidate / "index.html"
            if directory_index.is_file():
                return FileResponse(directory_index, headers=_private_headers(full_path))

        # 3. 具体结果页没有逐任务 HTML，但必须返回 noindex 的 summary 占位页，
        # 不能把首页的 index, follow 元数据误发给不执行 JavaScript 的爬虫。
        if full_path == "summary" or full_path.startswith("summary/"):
            private_index = _dist / "summary" / "index.html"
            if private_index.is_file():
                return FileResponse(private_index, headers=_private_headers(full_path))

        # 4. 其它未知路径兜底返回根 index.html。
        # 带任务 ID 的结果页已在上面单独处理。
        index = _dist / "index.html"
        if index.is_file():
            return FileResponse(index, headers=_private_headers(full_path))
        return JSONResponse(
            {"detail": "前端尚未构建，请运行 scripts/build.ps1"},
            status_code=503,
        )

else:

    @app.get("/", include_in_schema=False)
    async def dev_root():
        """前端未构建时的提示页，引导开发者用 dev.ps1 启动。"""
        return JSONResponse(
            {
                "app": settings.app_name,
                "version": settings.version,
                "message": "后端已就绪。前端尚未构建。",
                "howto": {
                    "开发模式": "powershell -ExecutionPolicy Bypass -File scripts/dev.ps1",
                    "构建前端": "powershell -ExecutionPolicy Bypass -File scripts/build.ps1",
                },
                "docs": "/docs",
                "health": "/api/health",
            }
        )
