"""POST /api/trends (사용자 입력부 Total Trend Agent -> 최신 트렌드 주제 탐색)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.graph.workflow import total_trend_graph
from backend.schemas.discovery import (
    TotalTrendRequest,
    TotalTrendResponse,
    TrendTopicItem,
)

router = APIRouter(prefix="/api", tags=["trends"])


@router.post("/trends", response_model=TotalTrendResponse)
async def discover_total_trends(request: TotalTrendRequest) -> TotalTrendResponse:
    """사용자 입력 단계에서 Total Trend Agent를 실행해 최신 트렌드 주제 목록을 반환합니다."""
    try:
        state_out = await total_trend_graph.ainvoke(
            {
                "category": request.category.strip(),
                "video_format": request.video_format,
                "benchmark_creator": request.benchmark_creator.strip()
                if request.benchmark_creator
                else None,
                "user_topic": request.user_topic.strip() if request.user_topic else None,
                "max_trends": request.max_trends,
            }
        )
        trends = [
            TrendTopicItem.model_validate(item)
            for item in state_out.get("total_trends", [])
        ]
        return TotalTrendResponse(
            category=request.category.strip(),
            user_topic=request.user_topic,
            overall_trend_brief=str(state_out.get("total_trend_brief", "")),
            trends=trends,
            is_mock=bool(state_out.get("total_trend_is_mock", False)),
            message=state_out.get("total_trend_message"),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"전체 트렌드 탐색 실패: {exc}") from exc
