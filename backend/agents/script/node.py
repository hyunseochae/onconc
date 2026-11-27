"""6번 Script Agent: LangGraph script_node.

[팀원 커스터마이징 가이드]
- 함수 시그니처 `async def script_node(state: CreatorAgentState) -> dict[str, Any]` 와
  반환 키(`generated_script`, `current_step`)를 유지하세요.
"""

from __future__ import annotations

import asyncio
from typing import Any

from backend.agents.script.agent import run_script_agent
from backend.graph.state import CreatorAgentState
from backend.schemas.analysis import AnalysisReport


async def script_node(state: CreatorAgentState) -> dict[str, Any]:
    """LangGraph analyze_graph에서 실행되는 비동기 Script 노드."""
    report_dict = state.get("analysis_report")
    if not report_dict:
        raise ValueError("script_node 실행에 필요한 analysis_report가 state에 없습니다.")

    analysis_report = AnalysisReport.model_validate(report_dict)
    category = state.get("category", "")
    user_topic = state.get("user_topic")
    selected_video = state.get("selected_video") or {}
    duration_seconds = selected_video.get("duration_seconds")

    script = await asyncio.to_thread(
        run_script_agent,
        analysis_report=analysis_report,
        category=category,
        user_topic=user_topic,
        duration_seconds=float(duration_seconds) if duration_seconds else None,
    )
    return {
        "generated_script": script.model_dump(),
        "current_step": "script_completed",
    }
