"""1~3번 Trend Agent: LangGraph trend_node.

[팀원 커스터마이징 가이드]
- 함수 시그니처 `async def trend_node(state: CreatorAgentState) -> dict[str, Any]` 와
  반환 키(`recommend_mode`, `recommended_videos`, `trend_is_mock`, `current_step`)를 유지하세요.
"""

from __future__ import annotations

import asyncio
from typing import Any

from backend.agents.trend.agent import run_trend_agent
from backend.graph.state import CreatorAgentState


async def trend_node(state: CreatorAgentState) -> dict[str, Any]:
    """LangGraph discovery_graph에서 실행되는 비동기 Trend 노드."""
    category = state.get("category", "").strip()
    benchmark_creator = state.get("benchmark_creator")
    user_topic = state.get("user_topic")
    max_results = int(state.get("max_results", 5))

    response = await asyncio.to_thread(
        run_trend_agent,
        category=category,
        benchmark_creator=benchmark_creator,
        user_topic=user_topic,
        max_results=max_results,
    )
    return {
        "recommend_mode": response.mode,
        "recommended_videos": [v.model_dump() for v in response.videos],
        "trend_is_mock": response.is_mock,
        "current_step": "trend_completed",
    }
