"""AI 视频总结路由：创建任务、读取结果、导出 Markdown、追问问答与思维导图。

设计说明
--------
总结与下载**共用同一套任务引擎**（`backend/jobs.py`），因此进度推送、取消、删除、
过期清理、落盘恢复这些能力全部直接复用，本模块只负责与「视频解读」相关的四件事：
创建总结任务、读结果、导出、以及建立在同一份字幕之上的问答与思维导图。

问答与导图都挂在 `{job_id}` 之下，而不是各自新建任务：它们的输入就是总结阶段
已经取回并落盘的那份字幕（`summary.json` 里的 `segments`）。这样既省掉重复解析平台，
也让「一次解析、四种用法」在数据模型上成立——总结、字幕文本、问答、导图共用一份素材。
"""

from __future__ import annotations

import asyncio
import json
import logging
import queue
import threading
import uuid
from typing import Any, AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse, StreamingResponse

from .. import auth, billing_store, database
from ..config import settings
from ..jobs import registry
from ..llm_client import LLMCancelled, is_configured
from ..mindmap import MindmapError, MindmapInput, run_mindmap
from ..models import (
    ActionResponse,
    JobCreateResponse,
    JobKind,
    JobMode,
    MindmapResult,
    QAMessage,
    QARequest,
    SummaryRequest,
    SummaryResult,
    SummarySegment,
    SubtitleDocument,
)
from ..qa import QAError, QAInput, run_qa
from ..subtitle_parser import Segment
from ..summarizer import render_markdown

logger = logging.getLogger(__name__)

router = APIRouter(tags=["summaries"])

# SSE 响应头：禁用中间层缓冲，否则增量文本会被攒着一次性下发，看不到逐字效果。
_STREAM_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _sse(payload: dict[str, Any]) -> str:
    """把一个数据帧编码成 SSE 文本。"""
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("/summaries", response_model=JobCreateResponse, summary="创建 AI 总结任务")
async def create_summary(payload: SummaryRequest, request: Request = None) -> JobCreateResponse:
    """创建总结任务并立即返回 job_id，取字幕与生成总结在后台线程进行。

    未配置 API Key 时直接返回可读提示，而不是先建任务再失败——
    这样用户不必等到任务跑完才知道少配了一个变量。
    """
    user = auth.get_current_user_from_request(request)
    if not is_configured():
        raise HTTPException(
            status_code=503,
            detail="尚未配置大模型 API Key，请在 .env 中设置 VIDGRAB_DASHSCOPE_API_KEY 后重启后端",
        )

    existing_job = registry.find_existing_summary(
        owner_user_id=str(user["id"]), url=payload.url,
        language=payload.language, is_auto=payload.is_auto,
    )
    if existing_job is not None:
        return JobCreateResponse(job_id=existing_job.id)

    request_key = payload.request_key or f"summary-{uuid.uuid4().hex}"
    allowed, usage = billing_store.reserve_usage(str(user["id"]), action="summary", request_key=request_key)
    if not allowed:
        if usage.get("duplicate"):
            raise HTTPException(status_code=409, detail="该总结请求已经提交，请到任务中心查看")
        raise HTTPException(status_code=429, detail=f"今日 AI 总结次数已用完（上限 {usage.get('limit', 0)} 次）")

    # 把解析阶段已知的元数据一并带上，后台线程就无需再次解析平台。
    # 注意 mode 固定为 center：总结没有「直接交付文件」这种形态，
    # 结果只能通过结果页查看，因此不提供 direct 模式。
    job = registry.create(
        url=payload.url,
        format_id=None,
        mode=JobMode.CENTER,
        kind=JobKind.SUMMARY,
        title=payload.title,
        thumbnail=payload.thumbnail,
        platform=payload.platform,
        owner_user_id=str(user["id"]) if user is not None else None,
        summary_request={
            "language": payload.language,
            "is_auto": payload.is_auto,
            "duration": payload.duration,
            "uploader": payload.uploader,
            "webpage_url": payload.webpage_url,
        },
    )
    try:
        if user is not None:
            database.assign_job_owner(job.id, str(user["id"]))
            billing_store.confirm_usage(request_key, job_id=job.id)
    except Exception as exc:  # noqa: BLE001 - 归属写入失败时不保留无主公开任务
        billing_store.release_usage(request_key)
        registry.delete(job.id)
        logger.exception("写入总结任务归属失败 job=%s", job.id)
        raise HTTPException(status_code=503, detail="任务初始化失败，请稍后重试") from exc
    logger.info("创建总结任务 job=%s url=%s", job.id, payload.url)
    return JobCreateResponse(job_id=job.id)


def _require_summary_job(job_id: str, request: Request | None = None):
    """取出当前用户自己的总结任务，并校验类型。"""
    job = registry.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    if request is not None:
        user = auth.get_current_user_from_request(request)
        owner_id = database.get_job_owner(job_id)
        if owner_id != str(user["id"]):
            raise HTTPException(status_code=404, detail="任务不存在")
        # 让重启后缺少 JSON owner 缓存的历史记录也能正确重试。
        job.owner_user_id = owner_id
    if job.kind is not JobKind.SUMMARY:
        raise HTTPException(status_code=409, detail="该任务不是总结任务")
    return job


def _require_ready_summary(job):
    """取出已完成的总结结果。

    「读总结」「提问」「生成导图」三处都需要同一份校验：任务必须成功跑完，
    且结果里真的含有字幕语义段（问答与导图都以它为唯一素材）。
    抽出来避免三处各写一遍错误码，也让提示文案始终一致。
    """
    snapshot = job.snapshot()

    if snapshot.status.value in ("error", "cancelled"):
        raise HTTPException(
            status_code=409,
            detail=snapshot.error or "该总结任务未成功完成",
        )
    if snapshot.status.value != "finished":
        raise HTTPException(status_code=409, detail="总结尚未完成，请稍候")

    result = registry.summary_result(job)
    if result is None:
        raise HTTPException(status_code=410, detail="总结结果已被清理，请重新生成")
    if not result.segments:
        raise HTTPException(status_code=409, detail="该任务没有可用的字幕内容，无法继续")
    return result


@router.get(
    "/jobs/{job_id}/subtitle",
    response_model=SubtitleDocument,
    summary="读取已提取的完整字幕（无需等待 AI 总结）",
)
async def get_job_subtitle(job_id: str, request: Request = None) -> SubtitleDocument:
    job = _require_summary_job(job_id, request)
    document = registry.subtitle_result(job)
    if document is not None:
        return document
    snapshot = job.snapshot()
    if snapshot.status.value in ("error", "cancelled"):
        raise HTTPException(status_code=409, detail=snapshot.error or "字幕获取未成功")
    raise HTTPException(status_code=409, detail="正在获取字幕，请稍候")


def _require_subtitle_segments(job) -> list[Segment]:
    """问答优先复用已落盘的字幕，兼容此前只有 summary.json 的历史任务。"""
    document = registry.subtitle_result(job)
    if document is not None and document.segments:
        segments = _to_segments(document.segments)
        # 模型上下文仍受字符预算限制，字幕 Tab 则展示未截断全文。
        from ..subtitle_parser import truncate_segments
        return truncate_segments(segments, settings.summary_max_chars)[0]
    result = _require_ready_summary(job)
    return _to_segments(result.segments)


@router.get(
    "/jobs/{job_id}/summary",
    response_model=SummaryResult,
    summary="读取总结结果",
)
async def get_summary(job_id: str, request: Request = None) -> SummaryResult:
    """返回结构化的总结结果。任务未完成或失败时给出明确状态码。"""
    return _require_ready_summary(_require_summary_job(job_id, request))


@router.get(
    "/jobs/{job_id}/summary/markdown",
    response_class=PlainTextResponse,
    summary="导出总结为 Markdown",
)
async def export_summary_markdown(job_id: str, request: Request = None) -> PlainTextResponse:
    """返回可直接保存的 Markdown 文本。"""
    job = _require_summary_job(job_id, request)
    snapshot = job.snapshot()

    if snapshot.status.value != "finished":
        raise HTTPException(status_code=409, detail="总结尚未完成，请稍候")

    result = registry.summary_result(job)
    if result is None:
        raise HTTPException(status_code=410, detail="总结结果已被清理，请重新生成")

    markdown = render_markdown(
        result,
        title=snapshot.title,
        url=snapshot.url,
    )
    # 文件名交给浏览器时按 UTF-8 编码，避免中文标题乱码
    filename = f"{snapshot.title}.md".replace('"', "'")
    return PlainTextResponse(
        markdown,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{_quote_filename(filename)}"
        },
    )


def _quote_filename(name: str) -> str:
    """按 RFC 5987 编码文件名。"""
    from urllib.parse import quote

    return quote(name, safe="")


@router.post(
    "/jobs/{job_id}/summary/retry",
    response_model=ActionResponse,
    summary="重试失败的总结任务",
)
async def retry_summary(job_id: str, request: Request = None) -> ActionResponse:
    """用一个新任务重跑同样的总结。

    不原地复活旧任务：旧任务的输出目录可能残留半成品结果，新建任务能保证
    状态与产物干净，也避免与删除、清理逻辑产生竞态。
    """
    job = _require_summary_job(job_id, request)
    if not job.is_terminal():
        return ActionResponse(ok=False, message="任务仍在进行中，无需重试")

    if not is_configured():
        raise HTTPException(
            status_code=503,
            detail="尚未配置大模型 API Key，请在 .env 中设置 VIDGRAB_DASHSCOPE_API_KEY 后重启后端",
        )

    if request is not None:
        user = auth.get_current_user_from_request(request)
        allowed, usage = billing_store.reserve_usage(
            str(user["id"]), action="summary", request_key=f"summary-retry-{job_id}",
        )
        if not allowed:
            if usage.get("duplicate"):
                raise HTTPException(status_code=409, detail="该总结重试已经提交，请到任务中心查看")
            raise HTTPException(status_code=429, detail=f"今日 AI 总结次数已用完（上限 {usage.get('limit', 0)} 次）")
        retry_request_key = f"summary-retry-{job_id}"

    summary_request = job.summary_request or {}
    new_job = registry.create(
        url=job.url,
        format_id=None,
        mode=JobMode.CENTER,
        kind=JobKind.SUMMARY,
        title=job.title,
        thumbnail=job.thumbnail,
        platform=job.platform,
        owner_user_id=job.owner_user_id,
        summary_request=summary_request,
    )
    try:
        if job.owner_user_id is not None:
            database.assign_job_owner(new_job.id, str(job.owner_user_id))
        if request is not None:
            billing_store.confirm_usage(retry_request_key, job_id=new_job.id)
    except Exception as exc:  # noqa: BLE001
        registry.delete(new_job.id)
        logger.exception("写入重试任务归属失败 job=%s", new_job.id)
        raise HTTPException(status_code=503, detail="任务初始化失败，请稍后重试") from exc
    logger.info("重试总结任务 job=%s -> %s", job_id, new_job.id)
    return ActionResponse(ok=True, message=new_job.id)


# --------------------------------------------------------------------------
# AI 问答
# --------------------------------------------------------------------------


def _to_segments(segments: list[SummarySegment]) -> list[Segment]:
    """把落盘的 API 模型转回字幕解析模块的语义段。

    问答与导图的提示词组装都复用 `subtitle_parser` / `qa` / `mindmap` 里的实现，
    它们接受的是 `Segment`。编号按顺序重排，保证与字幕文本的先后一致。
    """
    return [
        Segment(index=index, start=item.start, end=item.end, text=item.text)
        for index, item in enumerate(segments)
    ]


def _qa_input(job, payload: QARequest, segments: list[Segment]) -> QAInput:
    """组装一次问答的输入。"""
    request = job.summary_request or {}
    return QAInput(
        segments=segments,
        question=payload.question,
        history=payload.history,
        title=job.title,
        duration=request.get("duration"),
        uploader=request.get("uploader"),
    )


@router.post("/jobs/{job_id}/qa", summary="对视频内容提问（流式作答）")
async def ask_question(job_id: str, payload: QARequest, request: Request = None) -> StreamingResponse:
    """围绕该视频的字幕提问，逐字返回回答。

    为什么用 POST + SSE 而不是 `EventSource`：历史对话要作为请求体传过去，
    而 `EventSource` 只支持 GET，把多轮历史塞进 URL 是不可行的。

    取消策略：客户端断开时生成器被关闭，`finally` 里置位取消标记，
    仍在跑的模型调用会在下一帧中断，不会继续消耗额度。
    """
    job = _require_summary_job(job_id, request)
    _require_ready_summary(job)

    if not is_configured():
        raise HTTPException(
            status_code=503,
            detail="尚未配置大模型 API Key，请在 .env 中设置 VIDGRAB_DASHSCOPE_API_KEY 后重启后端",
        )

    if request is not None:
        user = auth.get_current_user_from_request(request)
        qa_request_key = payload.request_key or f"qa-{job_id}-{uuid.uuid4().hex}"
        allowed, usage = billing_store.reserve_usage(
            str(user["id"]), action="qa", request_key=qa_request_key, job_id=job_id,
        )
        if not allowed:
            if usage.get("duplicate"):
                raise HTTPException(status_code=409, detail="该问题已经提交，请稍候查看回答")
            raise HTTPException(status_code=429, detail=f"今日 AI 问答次数已用完（上限 {usage.get('limit', 0)} 次）")
        billing_store.confirm_usage(qa_request_key, job_id=job_id)

    data = _qa_input(job, payload, _require_subtitle_segments(job))
    loop = asyncio.get_running_loop()
    outbox: asyncio.Queue = asyncio.Queue()
    cancelled = threading.Event()

    def push(item: dict[str, Any]) -> None:
        """worker 线程 → 事件循环的单向投递。

        增量回调是在 `chat()` 的读取线程里同步执行的，必须用
        `call_soon_threadsafe` 才能安全地唤醒事件循环。

        注意这里绑定的是「响应生成期间正在运行的那个循环」：调用方必须保证
        创建响应与消费响应体发生在同一个事件循环内（Starlette 就是这么做的），
        否则投递目标已经关闭，增量会全部丢失、前端一直转圈。
        """
        try:
            loop.call_soon_threadsafe(outbox.put_nowait, item)
        except RuntimeError:
            # 事件循环已关闭（客户端提前断开），丢弃剩余帧即可
            pass

    def worker() -> None:
        try:
            answer = run_qa(
                data,
                on_delta=lambda delta: push({"delta": delta}),
                should_cancel=cancelled.is_set,
            )
            push({"done": True, "answer": answer})
            registry.append_conversation(job, payload.question, answer)
        except LLMCancelled:
            push({"stopped": True})
        except QAError as exc:
            push({"error": exc.message})
        except Exception:  # noqa: BLE001 - 兜底，防止线程静默死亡让前端一直转圈
            logger.exception("问答发生未预期错误 job=%s", job_id)
            push({"error": "问答时发生内部错误，请重试"})
        finally:
            push({"_end": True})

    async def event_stream() -> AsyncIterator[str]:
        threading.Thread(target=worker, name=f"qa-{job_id}", daemon=True).start()
        try:
            while True:
                item = await outbox.get()
                if item.get("_end"):
                    break
                yield _sse(item)
        finally:
            cancelled.set()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers=_STREAM_HEADERS,
    )


@router.get("/jobs/{job_id}/qa", response_model=list[QAMessage], summary="读取问答会话")
async def get_conversation(job_id: str, request: Request = None) -> list[QAMessage]:
    """返回该任务已保存的问答记录，按时间正序。"""
    job = _require_summary_job(job_id, request)
    messages: list[QAMessage] = []
    for item in registry.conversation(job):
        role = str(item.get("role") or "")
        content = str(item.get("content") or "")
        # 磁盘上的记录可能来自更早的版本或被手工改坏，这里逐条校验而不是整体失败
        if role not in ("user", "assistant") or not content:
            continue
        messages.append(QAMessage(role=role, content=content))
    return messages


@router.delete("/jobs/{job_id}/qa", response_model=ActionResponse, summary="清空问答会话")
async def clear_conversation(job_id: str, request: Request = None) -> ActionResponse:
    """清空该任务的问答记录。"""
    job = _require_summary_job(job_id, request)
    registry.clear_conversation(job)
    return ActionResponse(ok=True, message="对话已清空")


# --------------------------------------------------------------------------
# 思维导图
# --------------------------------------------------------------------------


@router.get("/jobs/{job_id}/mindmap", response_model=MindmapResult, summary="读取已生成的思维导图")
async def get_mindmap(job_id: str, request: Request = None) -> MindmapResult:
    """只读缓存。

    刻意不让 GET 触发生成：一次导图生成要调用模型、耗时数十秒，
    挂在 GET 上既不符合语义，也容易在反向代理或浏览器重试时被重复触发。
    """
    job = _require_summary_job(job_id, request)
    _require_ready_summary(job)

    result = registry.mindmap_result(job)
    if result is None:
        raise HTTPException(status_code=404, detail="思维导图尚未生成")
    return result


@router.post("/jobs/{job_id}/mindmap", response_model=MindmapResult, summary="生成思维导图")
async def create_mindmap(job_id: str, request: Request = None) -> MindmapResult:
    """按需生成一次思维导图，之后直接返回缓存结果。

    幂等：已生成过就直接返回，不重复消耗模型额度；并发请求由任务上的锁串行化，
    第二个请求会等第一个跑完后拿到同一份结果。
    """
    job = _require_summary_job(job_id, request)
    result = _require_ready_summary(job)

    if not is_configured():
        raise HTTPException(
            status_code=503,
            detail="尚未配置大模型 API Key，请在 .env 中设置 VIDGRAB_DASHSCOPE_API_KEY 后重启后端",
        )

    cached = registry.mindmap_result(job)
    if cached is not None:
        return cached

    if request is not None:
        user = auth.get_current_user_from_request(request)
        mindmap_request_key = f"mindmap-{job_id}"
        allowed, usage = billing_store.reserve_usage(
            str(user["id"]), action="mindmap", request_key=mindmap_request_key, job_id=job_id,
        )
        if not allowed and not usage.get("duplicate"):
            raise HTTPException(status_code=429, detail=f"今日思维导图生成次数已用完（上限 {usage.get('limit', 0)} 次）")
        if allowed:
            billing_store.confirm_usage(mindmap_request_key, job_id=job_id)

    request_data = job.summary_request or {}
    data = MindmapInput(
        segments=_to_segments(result.segments),
        title=job.title,
        duration=request_data.get("duration"),
        uploader=request_data.get("uploader"),
    )

    def generate() -> MindmapResult:
        with job.mindmap_lock:
            existing = registry.mindmap_result(job)
            if existing is not None:
                return existing
            fresh = run_mindmap(data)
            fresh.subtitle_language = result.subtitle_language
            registry.save_mindmap(job, fresh)
            return fresh

    try:
        mindmap = await asyncio.to_thread(generate)
    except MindmapError as exc:
        raise HTTPException(status_code=502, detail=exc.message) from exc

    logger.info("思维导图生成完成 job=%s 一级分支=%d", job_id, len(mindmap.root.children))
    return mindmap