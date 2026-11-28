"""1~3번 YouTube Trend Agent: LangGraph youtube_trend_node (기존 trend_node 호환 유지).

[팀원 커스터마이징 가이드]
- 함수 시그니처 `async def trend_node(state: CreatorAgentState) -> dict[str, Any]` 와
  반환 키(`recommend_mode`, `recommended_videos`, `trend_is_mock`, `current_step`)를 유지하세요.
"""

from __future__ import annotations

import asyncio
from typing import Any

from backend.agents.trend.agent import run_youtube_trend_agent
from backend.graph.state import CreatorAgentState


async def trend_node(state: CreatorAgentState) -> dict[str, Any]:
    """LangGraph discovery_graph(youtube_trend_graph)에서 실행되는 비동기 YouTube Trend 노드."""
    category = state.get("category", "").strip()
    video_format = state.get("video_format", "all")
    benchmark_creator = state.get("benchmark_creator")
    selected_trend = state.get("selected_trend")
    user_topic = state.get("user_topic") or selected_trend
    search_query = state.get("search_query")
    max_results = int(state.get("max_results", 5))

    response = await asyncio.to_thread(
        run_youtube_trend_agent,
        category=category,
        benchmark_creator=benchmark_creator,
        user_topic=user_topic,
        max_results=max_results,
        search_query=search_query,
        video_format=video_format,
    )
    return {
        "video_format": response.video_format,
        "recommend_mode": response.mode,
        "recommended_videos": [v.model_dump() for v in response.videos],
        "trend_is_mock": response.is_mock,
        "recommend_search_query": response.search_query_used,
        "recommend_message": response.message,
        "current_step": "youtube_trend_completed",
    }


youtube_trend_node = trend_node
