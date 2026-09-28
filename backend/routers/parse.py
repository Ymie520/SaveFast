"""视频解析路由。"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from ..models import ParseRequest, ParseResponse
from ..ytdlp_service import ParseError, probe

logger = logging.getLogger(__name__)

router = APIRouter(tags=["parse"])


@router.post("/parse", response_model=ParseResponse, summary="解析视频链接")
async def parse_video(payload: ParseRequest) -> ParseResponse:
    """解析链接，返回标题、封面、时长与可选清晰度档位。

    只提取元数据，不触发下载，通常 1-3 秒返回。
    """
    try:
        return probe(payload.url)
    except ParseError as exc:
        # 转成带可读信息的 4xx，而不是把 500 抛给用户
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
