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
    monkeypatch.setattr(
        total_trend_tools,
        "_fetch_youtube_kr_popular",
        lambda *args, **kwargs: [],
    )
    monkeypatch.setattr(
        total_trend_tools,
        "_fetch_google_trends_kr",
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
    monkeypatch.setattr(
        total_trend_tools,
        "_fetch_youtube_kr_popular",
        lambda *args, **kwargs: [],
    )
    monkeypatch.setattr(
        total_trend_tools,
        "_fetch_google_trends_kr",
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
    assert all(t.search_query for t in data.trends)


def test_nonsensical_input_is_blocked_without_hallucinating_mock_videos() -> None:
    from backend.agents.trend.agent import run_youtube_trend_agent
    from backend.services.youtube_api import build_clean_youtube_query

    bad_trend = total_trend_agent_mod.run_total_trend_agent(category="ㅁㄴㅇㄹ", user_topic="ㅋㅋㅋㅋ")
    assert bad_trend.trends == []
    assert bad_trend.message

    bad_rec = run_youtube_trend_agent(category="IT 리뷰", user_topic="ㅁㄴㅇㄹ")
    assert bad_rec.videos == []
    assert bad_rec.is_mock is False
    assert bad_rec.message

    clean_q = build_clean_youtube_query("IT 리뷰", "초보자가 무선 키보드에서 가장 많이 후회하는 실수 TOP 3")
    assert len(clean_q.split()) <= 4
    assert "키보드" in clean_q


def test_mukbang_and_cooking_profiles_are_separated() -> None:
    mukbang_profile = total_trend_tools._resolve_category_profile("먹방", None)
    assert all("요리" not in q and "레시피" not in q for q in mukbang_profile["yt_queries"])
    assert "먹방" in mukbang_profile["news_query"]
    assert "요리" not in mukbang_profile["news_query"]

    subtopic_profile = total_trend_tools._resolve_category_profile("요리/먹방", "먹방")
    assert all("요리" not in q for q in subtopic_profile["yt_queries"])

    cooking_profile = total_trend_tools._resolve_category_profile("요리", None)
    assert any("요리" in q or "레시피" in q for q in cooking_profile["yt_queries"])
    assert all("먹방" not in q for q in cooking_profile["yt_queries"])

    beauty_profile = total_trend_tools._resolve_category_profile("뷰티", None)
    assert all("패션" not in q and "코디" not in q for q in beauty_profile["yt_queries"])
    assert "뷰티" in beauty_profile["news_query"]

    fashion_profile = total_trend_tools._resolve_category_profile("패션", None)
    assert all("뷰티" not in q and "화장품" not in q for q in fashion_profile["yt_queries"])
    assert "패션" in fashion_profile["news_query"]

    male_fashion = total_trend_tools._resolve_category_profile("남성 패션", None)
    assert any("남자" in q or "남성" in q for q in male_fashion["yt_queries"])
    assert "남성" in male_fashion["news_query"]

    female_fashion = total_trend_tools._resolve_category_profile("여성 패션", None)
    assert any("여자" in q or "여성" in q for q in female_fashion["yt_queries"])
    assert "여성" in female_fashion["news_query"]


def test_youtube_trend_enforces_target_gender_query_and_filter() -> None:
    from backend.agents.trend.agent import (
        _enforce_gender_query,
        _extract_target_gender,
        _filter_by_target_gender,
    )

    assert _extract_target_gender("남성 패션", "겨울 아우터 추천") == "male"
    assert _extract_target_gender("여성 패션", "겨울 아우터 추천") == "female"
    assert _extract_target_gender("패션", "겨울 아우터 추천") is None

    assert _enforce_gender_query("겨울 아우터 추천", "male") == "남자 겨울 아우터 추천"
    assert _enforce_gender_query("남자 패딩 추천", "male") == "남자 패딩 추천"
    assert _enforce_gender_query("겨울 아우터 추천", "female") == "여자 겨울 아우터 추천"

    sample_videos = [
        {"video_id": "v1", "title": "올겨울 원피스 코트 코디 추천", "channel_name": "언니룩북", "description": "여자 겨울 코디", "quant_quality_score": 80.0},
        {"video_id": "v2", "title": "남자 겨울 아우터 패딩 추천 TOP 3", "channel_name": "맨즈코디", "description": "남자 코디", "quant_quality_score": 70.0},
    ]
    male_only = _filter_by_target_gender(sample_videos, "male")
    assert [v["video_id"] for v in male_only] == ["v2"]

