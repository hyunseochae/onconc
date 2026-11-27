"""5번 Analysis Agent: asyncio.to_thread 래핑된 LangGraph analysis_node."""

from __future__ import annotations

import asyncio
from typing import Any

from backend.agents.analysis.agent import run_analysis_agent
from backend.graph.state import CreatorAgentState


async def analysis_node(state: CreatorAgentState) -> dict[str, Any]:
    """동기 블로킹(yt-dlp, PySceneDetect, OpenCV)을 asyncio.to_thread로 격리해 실행합니다."""
    selected_video = state.get("selected_video") or {}
    category = state.get("category", "")
    user_topic = state.get("user_topic")

    report = await asyncio.to_thread(
        run_analysis_agent,
        selected_video=selected_video,
        category=category,
        user_topic=user_topic,
    )
    return {
        "analysis_report": report.model_dump(),
        "current_step": "analysis_completed",
    }
