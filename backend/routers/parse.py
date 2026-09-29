"""视频解析与字幕提取路由。"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, HTTPException

from ..config import settings
from ..models import ParseRequest, ParseResponse, SubtitleRequest, SubtitleResponse
from ..ytdlp_service import ParseError, SubtitleError, extract_subtitle, probe

logger = logging.getLogger(__name__)

router = APIRouter(tags=["parse"])


@router.post("/parse", response_model=ParseResponse, summary="解析视频链接")
async def parse_video(payload: ParseRequest) -> ParseResponse:
    """解析链接，返回标题、封面、时长、字幕轨道与清晰度档位。"""
    try:
        # yt-dlp 的 extract_info 是同步阻塞调用，不能直接占用 FastAPI 的事件循环。
        # 用线程执行并加总超时，避免某个平台网络异常时拖住其它请求。
        return await asyncio.wait_for(
            asyncio.to_thread(probe, payload.url),
            timeout=max(1, settings.parse_timeout),
        )
    except asyncio.TimeoutError:
        logger.warning("解析超时 url=%s timeout=%ss", payload.url, settings.parse_timeout)
        raise HTTPException(status_code=504, detail="解析超时，请检查网络后重试") from None
    except ParseError as exc:
        # 转成带可读信息的 4xx，而不是把 500 抛给用户
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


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
