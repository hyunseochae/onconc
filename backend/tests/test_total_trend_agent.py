"""사용자 입력부 Total Trend Agent 및 POST /api/trends 단위 테스트."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from backend.agents.total_trend import agent as total_trend_agent_mod
from backend.agents.total_trend.node import total_trend_node
from backend.app.main import app
from backend.graph.config import GraphConfig
from backend.schemas.discovery import TotalTrendResponse
from backend.tools import total_trend_tools


def test_total_trend_node_produces_valid_response_in_fallback_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(total_trend_agent_mod, "config", GraphConfig(openai_api_key=None, youtube_api_key=None))
    monkeypatch.setattr(
        total_trend_tools,
        "_fetch_google_news_headlines",
        lambda *args, **kwargs: [],
    )
    monkeypatch.setattr(
        total_trend_tools,
        "_fetch_youtube_signal_titles",
        lambda *args, **kwargs: [],
    )

    state_out = asyncio.run(
        total_trend_node(
            {
                "category": "IT 리뷰",
                "user_topic": "무선 키보드",
                "max_trends": 4,
            }
        )
    )
    assert state_out["current_step"] == "total_trend_completed"
    assert state_out["total_trend_is_mock"] is True
    assert len(state_out["total_trends"]) == 4

    validated = TotalTrendResponse(
        category="IT 리뷰",
        user_topic="무선 키보드",
        overall_trend_brief=state_out["total_trend_brief"],
        trends=state_out["total_trends"],
        is_mock=state_out["total_trend_is_mock"],
    )
    assert all(t.keyword and t.suggested_angle for t in validated.trends)


def test_post_api_trends_endpoint_returns_200(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(total_trend_agent_mod, "config", GraphConfig(openai_api_key=None, youtube_api_key=None))
    monkeypatch.setattr(
        total_trend_tools,
        "_fetch_google_news_headlines",
        lambda *args, **kwargs: [],
    )
    monkeypatch.setattr(
        total_trend_tools,
        "_fetch_youtube_signal_titles",
        lambda *args, **kwargs: [],
    )

    client = TestClient(app)
    resp = client.post(
        "/api/trends",
        json={"category": "요리/먹방", "max_trends": 3},
    )
    assert resp.status_code == 200, resp.text
    data = TotalTrendResponse.model_validate(resp.json())
    assert data.category == "요리/먹방"
    assert len(data.trends) == 3
