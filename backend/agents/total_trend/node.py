"""사용자 입력부 Total Trend Agent: LangGraph total_trend_node.

[팀원 커스터마이징 가이드]
- 함수 시그니처 `async def total_trend_node(state: CreatorAgentState) -> dict[str, Any]` 와
  반환 키(`total_trend_brief`, `total_trends`, `total_trend_is_mock`, `current_step`)를 유지하세요.
"""

from __future__ import annotations

import asyncio
from typing import Any

from backend.agents.total_trend.agent import run_total_trend_agent
from backend.graph.state import CreatorAgentState


async def total_trend_node(state: CreatorAgentState) -> dict[str, Any]:
    """LangGraph total_trend_graph에서 실행되는 비동기 Total Trend 노드."""
    category = state.get("category", "").strip()
    video_format = state.get("video_format", "all")
    benchmark_creator = state.get("benchmark_creator")
    user_topic = state.get("user_topic")
    max_trends = int(state.get("max_trends", 5))

    response = await asyncio.to_thread(
        run_total_trend_agent,
        category=category,
        benchmark_creator=benchmark_creator,
        user_topic=user_topic,
        max_trends=max_trends,
        video_format=video_format,
    )
    return {
        "total_trend_brief": response.overall_trend_brief,
        "total_trends": [t.model_dump() for t in response.trends],
        "total_trend_is_mock": response.is_mock,
        "total_trend_message": response.message,
        "current_step": "total_trend_completed",
    }
