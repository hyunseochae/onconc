"""POST /api/rag-script/pdf?variant=hybrid — 논문 근거 RAG 대본 PDF.

기존 /api/shooting-script/pdf(대본 다운로드 버튼)는 그대로 두고, 비교 실험·전환용으로 별도 라우트를 둡니다.
"""

from __future__ import annotations

import asyncio
import logging
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from backend.agents.rag_script.agent import run_rag_script_agent
from backend.rag.store import RagIndexMissing
from backend.schemas.rag_script import Variant
from backend.schemas.shooting_script import ShootingScriptRequest
from backend.services.pdf_renderer import render_shooting_script_pdf

router = APIRouter(prefix="/api", tags=["rag-script"])
logger = logging.getLogger(__name__)


@router.post("/rag-script/pdf")
async def download_rag_script_pdf(request: ShootingScriptRequest, variant: Variant = Query("hybrid")) -> Response:
    try:
        result = await asyncio.to_thread(run_rag_script_agent, request, variant)
        pdf_bytes = await asyncio.to_thread(render_shooting_script_pdf, result.script)
    except (RagIndexMissing, FileNotFoundError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("RAG 대본 PDF 생성 실패")
        raise HTTPException(status_code=500, detail=f"RAG 대본 PDF 생성 실패: {exc}") from exc

    filename = f"촬영대본_{variant}_{request.user_topic or request.category}_{request.target_length_sec}초.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=\"rag_script.pdf\"; filename*=UTF-8''{quote(filename)}",
            "X-Rag-Variant": variant,
            "X-Rag-Cited": str(len(result.cited_ids)),
        },
    )
