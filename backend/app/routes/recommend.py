"""POST /api/recommend (1~3번 YouTube Trend Agent: 카테고리/크리에이터 -> 추천 유튜브 영상 N개)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.graph.workflow import youtube_trend_graph
from backend.schemas.discovery import RecommendRequest, RecommendResponse, VideoCandidate

router = APIRouter(prefix="/api", tags=["recommend"])


@router.post("/recommend", response_model=RecommendResponse)
async def recommend_videos(request: RecommendRequest) -> RecommendResponse:
    """사용자 입력을 바탕으로 YouTube Trend Agent(youtube_trend_graph)를 실행해 추천 영상 목록을 반환합니다."""
    try:
        clean_category = (request.category or "").strip()
        clean_creator = request.benchmark_creator.strip() if request.benchmark_creator else None
        clean_topic = request.user_topic.strip() if request.user_topic else None
        state_out = await youtube_trend_graph.ainvoke(
            {
                "category": clean_category,
                "video_format": request.video_format,
                "benchmark_creator": clean_creator,
                "user_topic": clean_topic,
                "selected_trend": request.selected_trend.strip()
                if request.selected_trend
                else None,
                "search_query": request.search_query.strip()
                if request.search_query
                else None,
                "max_results": request.max_results,
            }
        )
        videos = [
            VideoCandidate.model_validate(item)
            for item in state_out.get("recommended_videos", [])
        ]
        mode = state_out.get("recommend_mode", "trending")
        return RecommendResponse(
            category=clean_category,
            video_format=state_out.get("video_format", request.video_format),
            benchmark_creator=clean_creator,
            user_topic=clean_topic,
            mode="creator" if mode == "creator" else "trending",
            is_mock=bool(state_out.get("trend_is_mock", False)),
            search_query_used=state_out.get("recommend_search_query"),
            message=state_out.get("recommend_message"),
            videos=videos,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"영상 추천 처리 실패: {exc}") from exc
