"""7번 Risk Agent 단독 검증 테스트 (mock_analysis_report + mock_generated_script 교차 검수)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from backend.agents.risk import agent as risk_agent_mod
from backend.agents.risk.node import risk_node
from backend.graph.config import GraphConfig
from backend.schemas.risk import RiskReport
from backend.tools.risk_tools import search_controversy_tool

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def test_risk_node_cross_verifies_original_and_script_fixtures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_dict = json.loads((FIXTURES_DIR / "mock_analysis_report.json").read_text(encoding="utf-8"))
    script_dict = json.loads((FIXTURES_DIR / "mock_generated_script.json").read_text(encoding="utf-8"))

    # 외부 API 키 없이 결정론적 교차 검증 경로 테스트
    monkeypatch.setattr(risk_agent_mod, "config", GraphConfig(openai_api_key=None))

    state_out = asyncio.run(
        risk_node(
            {
                "category": "IT 리뷰",
                "user_topic": "가성비 무선 키보드 TOP 3",
                "analysis_report": analysis_dict,
                "generated_script": script_dict,
            }
        )
    )
    report = RiskReport.model_validate(state_out["risk_report"])
    assert 0 <= report.overall_risk_score <= 100
    assert len(report.risk_items) >= 2
    assert len(report.simulated_comments) >= 1
    assert len(report.mitigations) >= 1

    categories = {item.category for item in report.risk_items}
    assert "뒷광고/표시광고" in categories
    assert "허위/과장 정보" in categories or "초상권/개인정보" in categories
    assert any(
        item.evidence_frame_url and item.evidence_frame_url.startswith("/media/")
        for item in report.risk_items
    )


def test_search_controversy_tool_matches_guidelines() -> None:
    res = search_controversy_tool.invoke({"query": "뒷광고 협찬 표기"})
    assert res["ok"] is True
    assert res["matched_count"] >= 1
    assert any(g["category"] == "뒷광고/표시광고" for g in res["guidelines"])
