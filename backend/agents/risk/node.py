"""7번 Risk Agent: LangGraph risk_node."""

from __future__ import annotations

import asyncio
from typing import Any

from backend.agents.risk.agent import run_risk_agent
from backend.graph.state import CreatorAgentState
from backend.schemas.analysis import AnalysisReport
from backend.schemas.script import GeneratedScript


async def risk_node(state: CreatorAgentState) -> dict[str, Any]:
    """LangGraph analyze_graph에서 실행되는 비동기 Risk 노드."""
    analysis_dict = state.get("analysis_report")
    script_dict = state.get("generated_script")
    if not analysis_dict or not script_dict:
        raise ValueError("risk_node 실행에 필요한 analysis_report 또는 generated_script가 state에 없습니다.")

    analysis_report = AnalysisReport.model_validate(analysis_dict)
    generated_script = GeneratedScript.model_validate(script_dict)

    risk_report = await asyncio.to_thread(
        run_risk_agent,
        analysis_report=analysis_report,
        generated_script=generated_script,
        category=state.get("category", ""),
        user_topic=state.get("user_topic"),
    )
    return {
        "risk_report": risk_report.model_dump(),
        "current_step": "risk_completed",
    }
