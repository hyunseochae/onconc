"""POST /api/shooting-script/pdf — 최종 리포트 '대본 다운로드' (Shooting Script Agent → PDF)."""

from __future__ import annotations

import asyncio
import logging
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from backend.agents.shooting_script.agent import run_shooting_script_agent
from backend.schemas.shooting_script import ShootingScriptRequest
from backend.services.pdf_renderer import render_shooting_script_pdf

router = APIRouter(prefix="/api", tags=["shooting-script"])
logger = logging.getLogger(__name__)


@router.post("/shooting-script/pdf")
async def download_shooting_script_pdf(request: ShootingScriptRequest) -> Response:
    """스토리보드 장면 + 나락감지 결과로 촬영 대본을 생성해 PDF로 반환합니다."""
    try:
        script = await asyncio.to_thread(run_shooting_script_agent, request)
        pdf_bytes = await asyncio.to_thread(render_shooting_script_pdf, script)
    except Exception as exc:
        logger.exception("촬영 대본 PDF 생성 실패")
        raise HTTPException(status_code=500, detail=f"촬영 대본 PDF 생성 실패: {exc}") from exc

    filename = f"촬영대본_{request.user_topic or request.category}_{request.target_length_sec}초.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=\"shooting_script.pdf\"; filename*=UTF-8''{quote(filename)}",
        },
    )
