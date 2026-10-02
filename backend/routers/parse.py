"""视频解析与字幕提取路由。"""

from __future__ import annotations

import asyncio
import logging
import uuid

from fastapi import APIRouter, HTTPException, Request

from .. import auth, billing_store
from ..config import settings
from ..models import ParseRequest, ParseResponse, SubtitleRequest, SubtitleResponse
from ..ytdlp_service import ParseError, SubtitleError, extract_subtitle, probe

logger = logging.getLogger(__name__)

router = APIRouter(tags=["parse"])


@router.post("/parse", response_model=ParseResponse, summary="解析视频链接")
async def parse_video(payload: ParseRequest, request: Request) -> ParseResponse:
    """解析链接；成功后确认一次解析次数，失败释放预留。"""
    user = auth.get_current_user_from_request(request)
    request_key = payload.request_key or f"parse-{uuid.uuid4().hex}"
    reserved, state = billing_store.reserve_usage(str(user["id"]), action="parse", request_key=request_key)
    if not reserved:
        if state.get("duplicate") and state.get("request_status") == "confirmed":
            raise HTTPException(status_code=409, detail="该解析请求已经完成，请直接使用已有结果")
        raise HTTPException(status_code=429, detail=f"今日解析次数已用完（上限 {state.get('limit', 0)} 次）")
    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(probe, payload.url),
            timeout=max(1, settings.parse_timeout),
        )
        billing_store.confirm_usage(request_key)
        return result
    except asyncio.TimeoutError:
        billing_store.release_usage(request_key)
        logger.warning("解析超时 url=%s timeout=%ss", payload.url, settings.parse_timeout)
        raise HTTPException(status_code=504, detail="解析超时，请检查网络后重试") from None
    except ParseError as exc:
        billing_store.release_usage(request_key)
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except Exception:
        billing_store.release_usage(request_key)
        raise


@router.post("/subtitles", response_model=SubtitleResponse, summary="提取字幕正文")
async def subtitles(payload: SubtitleRequest) -> SubtitleResponse:
    """提取一条字幕正文，不触发视频下载。"""
    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(
                extract_subtitle,
                payload.url,
                payload.language,
                payload.is_auto,
                payload.format,
            ),
            timeout=max(1, settings.parse_timeout),
        )
    except asyncio.TimeoutError:
        logger.warning("字幕提取超时 url=%s timeout=%ss", payload.url, settings.parse_timeout)
        raise HTTPException(status_code=504, detail="字幕提取超时，请检查网络后重试") from None
    except SubtitleError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return SubtitleResponse(
        url=payload.url,
        title=result.title,
        language=result.language,
        is_auto=result.is_auto,
        format=result.format,
        content=result.content,
    )
