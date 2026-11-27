"""분석 근거 기반 제목 후보 API."""

import asyncio

from fastapi import APIRouter

from backend.agents.script.titles import generate_title_ideas
from backend.schemas.titles import TitleIdeasRequest, TitleIdeasResponse

router = APIRouter(prefix="/api", tags=["titles"])


@router.post("/title-ideas", response_model=TitleIdeasResponse)
async def create_title_ideas(request: TitleIdeasRequest) -> TitleIdeasResponse:
    return await asyncio.to_thread(generate_title_ideas, request)
