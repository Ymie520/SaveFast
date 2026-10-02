"""任务路由：创建、查询、SSE 进度、取消、文件下发、删除。"""

from __future__ import annotations

import json
import logging
import uuid
from typing import Any, Iterator, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse

from .. import auth, billing_store, database
from ..jobs import registry
from ..models import (
    ActionResponse,
    JobCreateRequest,
    JobCreateResponse,
    JobDetail,
)
from ..ytdlp_service import DOUYIN_DIRECT_PREFIX, FORMAT_AUDIO_MP3, FORMAT_BEST

logger = logging.getLogger(__name__)

router = APIRouter(tags=["jobs"])


def _require_owned_job(job_id: str, request: Request):
    """读取当前用户自己的任务；不存在或不属于当前用户时统一返回 404。"""
    user = auth.get_current_user_from_request(request)
    job = registry.get(job_id)
    if job is None or database.get_job_owner(job_id) != str(user["id"]):
        # 不向用户泄露其它账号是否拥有这个任务 ID。
        raise HTTPException(status_code=404, detail="任务不存在")
    return job

# SSE 响应头。
# X-Accel-Buffering 用于禁用 nginx 及部分反向代理的响应缓冲，
# 否则事件会被攒起来一次性下发，进度条就不动了。
# 详见 `README.md`中的相关约束 10 条。
_SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


@router.post("/jobs", response_model=JobCreateResponse, summary="创建下载任务")
async def create_job(payload: JobCreateRequest, request: Request) -> JobCreateResponse:
    """创建任务并立即返回 job_id，下载在后台线程进行。"""
    user = auth.get_current_user_from_request(request)
    owner_id = str(user["id"])
    format_id = payload.format_id or FORMAT_BEST

    # 校验 format_id 合法性：只允许内置令牌或 yt-dlp 格式表达式
    if not _is_valid_format_id(format_id):
        raise HTTPException(status_code=400, detail="无效的清晰度选项，请重新解析链接")

    request_key = payload.request_key or f"download-{uuid.uuid4().hex}"
    reserved, state = billing_store.reserve_usage(owner_id, action="download", request_key=request_key)
    if not reserved:
        if state.get("duplicate"):
            raise HTTPException(status_code=409, detail="该下载请求已经提交，请到任务中心查看")
        raise HTTPException(status_code=429, detail=f"今日创建下载任务次数已用完（上限 {state.get('limit', 0)} 次）")

    job = registry.create(
        url=payload.url,
        format_id=format_id,
        mode=payload.mode,
        title=payload.title,
        thumbnail=payload.thumbnail,
        platform=payload.platform,
        format_label=payload.format_label,
        subtitle_language=payload.subtitle_language,
        subtitle_is_auto=payload.subtitle_is_auto,
        owner_user_id=str(user["id"]),
    )
    try:
        database.assign_job_owner(job.id, owner_id)
        billing_store.confirm_usage(request_key, job_id=job.id)
    except Exception as exc:  # noqa: BLE001 - 归属写入失败时不暴露无主任务
        billing_store.release_usage(request_key)
        registry.delete(job.id)
        logger.exception("写入任务归属失败 job=%s", job.id)
        raise HTTPException(status_code=503, detail="任务初始化失败，请稍后重试") from exc
    logger.info(
        "创建任务 job=%s url=%s format=%s subtitle=%s",
        job.id,
        payload.url,
        format_id,
        payload.subtitle_language or "无",
    )
    return JobCreateResponse(job_id=job.id)


def _is_valid_format_id(value: str) -> bool:
    """宽松校验：内置令牌、抖音直链档位，或由数字/字母/加号/斜杠/方括号/下划线/点/星号组成。"""
    if value in (FORMAT_BEST, FORMAT_AUDIO_MP3, "__audio_m4a__"):
        return True
    if value.startswith(DOUYIN_DIRECT_PREFIX):
        return _is_valid_douyin_direct(value)
    if not value or len(value) > 200:
        return False
    allowed = set("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ+-_./[]*:=<>")
    return all(ch in allowed for ch in value)


# 抖音直链只会来自这些 CDN 域名。format_id 由前端回传，属于外部输入，
# 必须限定域名，否则等于把任意地址交给服务端去请求（SSRF）。
_DOUYIN_CDN_SUFFIXES: tuple[str, ...] = (
    "douyinvod.com",
    "douyinpic.com",
    "douyincdn.com",
    "douyinstatic.com",
    "snssdk.com",
    "amemv.com",
    "byteimg.com",
    "ixigua.com",
    "pstatp.com",
)


def _is_valid_douyin_direct(value: str) -> bool:
    """校验抖音直链档位：`douyin::<aweme_id>::<https 直链>`。"""
    payload = value[len(DOUYIN_DIRECT_PREFIX) :]
    aweme_id, separator, direct_url = payload.partition("::")
    if not separator or not aweme_id.isdigit() or not direct_url or len(direct_url) > 2000:
        return False

    parsed = urlparse(direct_url)
    if parsed.scheme != "https" or not parsed.netloc:
        return False
    host = (parsed.hostname or "").lower()
    return any(host == suffix or host.endswith("." + suffix) for suffix in _DOUYIN_CDN_SUFFIXES)


@router.get("/jobs", response_model=list[JobDetail], summary="任务列表")
async def list_jobs(request: Request) -> list[JobDetail]:
    """只返回当前用户创建的任务。"""
    user = auth.get_current_user_from_request(request)
    owner_id = str(user["id"])
    job_ids = database.list_job_ids_for_user(owner_id)
    jobs = [
        job
        for job in (registry.get(job_id) for job_id in job_ids)
        if job is not None
    ]
    jobs.sort(key=lambda job: job.created_at, reverse=True)
    return [job.snapshot() for job in jobs]


@router.get("/jobs/{job_id}", response_model=JobDetail, summary="任务详情")
async def get_job(job_id: str, request: Request) -> JobDetail:
    job = _require_owned_job(job_id, request)
    return job.snapshot()


@router.get("/jobs/{job_id}/events", summary="任务进度事件流（SSE）")
async def job_events(job_id: str, request: Request) -> StreamingResponse:
    """SSE 实时推送任务状态。

    首帧立即推送当前快照，之后在状态变化时推送；任务进入终态后推完最后一帧即关闭。
    每 20 秒发送一次注释行作为心跳，防止中间层断开空闲连接。
    """
    _require_owned_job(job_id, request)

    def event_stream() -> Iterator[str]:
        for payload in registry.stream(job_id):
            if payload is None:
                # 心跳：SSE 注释行，客户端会忽略
                yield ": ping\n\n"
                continue
            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


@router.post("/jobs/{job_id}/cancel", response_model=ActionResponse, summary="取消任务")
async def cancel_job(job_id: str, request: Request) -> ActionResponse:
    """置位取消信号。下载线程会在下次进度回调时干净地中断。"""
    job = _require_owned_job(job_id, request)
    if job.is_terminal():
        return ActionResponse(ok=False, message="任务已结束，无需取消")
    registry.cancel(job_id)
    return ActionResponse(ok=True, message="已请求取消")


@router.get("/jobs/{job_id}/file", summary="下载产物文件")
async def download_file(
    job_id: str,
    request: Request,
    disposition: str = Query(
        "attachment",
        pattern="^(attachment|inline)$",
        description="attachment 触发下载，inline 供页面内预览",
    ),
) -> FileResponse:
    """下发文件。

    支持 Range 请求头（由 Starlette FileResponse 原生实现），
    因此浏览器与播放器可以断点续传或拖动进度。
    """
    job = _require_owned_job(job_id, request)

    snapshot = job.snapshot()
    if snapshot.status.value != "finished":
        raise HTTPException(status_code=409, detail="任务尚未完成，文件暂不可用")

    path = job.file_path()
    if path is None:
        raise HTTPException(status_code=410, detail="文件已被清理，请重新下载")

    return FileResponse(
        path,
        filename=snapshot.filename or path.name,
        content_disposition_type=disposition,
    )


@router.delete("/jobs/{job_id}", response_model=ActionResponse, summary="删除任务")
async def delete_job(job_id: str, request: Request) -> ActionResponse:
    """删除当前用户的任务记录与磁盘产物。进行中的任务会先被取消。"""
    _require_owned_job(job_id, request)
    if not registry.delete(job_id):
        raise HTTPException(status_code=404, detail="任务不存在")
    database.remove_job_owner(job_id)
    return ActionResponse(ok=True, message="已删除")
