"""YouTube Trend Agent 4계층 오리지널 크리에이터 필터 단위 테스트."""

from __future__ import annotations

from unittest.mock import PropertyMock, patch

from backend.agents.trend.agent import (
    _assess_clipfarm_risk,
    _build_creator_friendly_query,
    _enrich_quality_metrics,
    _filter_clipfarm_candidates,
)
from backend.graph.config import GraphConfig


def test_assess_clipfarm_risk_flags_tts_reupload_and_factory_channel() -> None:
    clipfarm_video = {
        "video_id": "spam1",
        "title": "충격 ㄷㄷ 외국인들이 난리난 아이폰 숨겨진 기능",
        "description": "영상 출처: 틱톡 @foreign_clip / 클로바더빙으로 제작했습니다.",
        "channel_name": "1분 이슈 모음",
        "duration_seconds": 38,
        "view_count": 320_000,
        "like_count": 2_400,
        "comment_count": 12,
    }
    penalty, flags = _assess_clipfarm_risk(
        clipfarm_video,
        subs=2_800,
        video_count=340,
        like_rate=0.75,
    )
    assert penalty >= 50.0
    assert any("재업로드/TTS신호" in f for f in flags)
    assert any("공장형업로드" in f for f in flags)
    assert any("조회수대비초저댓글" in f for f in flags)


def test_assess_clipfarm_risk_distinguishes_affiliate_shorts_vs_established_longform() -> None:
    affiliate_shorts = {
        "video_id": "aff1",
        "title": "모르면 손해! 다이소 꿀템 TOP3",
        "description": "구매 링크는 프로필 링크 확인! 이 포스팅은 쿠팡 파트너스 활동의 일환으로 수수료를 제공받습니다.",
        "channel_name": "꿀팁 쇼츠",
        "duration_seconds": 42,
        "view_count": 85_000,
        "like_count": 900,
        "comment_count": 15,
    }
    short_penalty, short_flags = _assess_clipfarm_risk(
        affiliate_shorts,
        subs=4_500,
        video_count=180,
        like_rate=1.06,
    )
    assert short_penalty >= 40.0
    assert any("어필리에이트팜" in f for f in short_flags)

    established_longform = {
        "video_id": "orig_long",
        "title": "갤럭시 S25 울트라 2주 실사용 솔직 리뷰 (카메라·배터리 비교)",
        "description": "직접 구매해서 2주간 써본 후기입니다. 쿠팡 파트너스 링크가 포함되어 있습니다.",
        "channel_name": "테크리뷰어 민수",
        "duration_seconds": 620,
        "view_count": 210_000,
        "like_count": 8_200,
        "comment_count": 480,
    }
    long_penalty, long_flags = _assess_clipfarm_risk(
        established_longform,
        subs=145_000,
        video_count=130,
        like_rate=3.9,
    )
    assert long_penalty == 0.0
    assert long_flags == []


def test_enrich_quality_metrics_ranks_original_creator_above_tiny_clipfarm_outlier() -> None:
    videos = [
        {
            "video_id": "clip_outlier",
            "title": "충격 실화 ㄷㄷ 해외 반응 터진 1분 요약",
            "description": "출처: tiktok @viral / 타입캐스트 더빙",
            "channel_id": "ch_spam",
            "channel_name": "쇼츠 랭킹 모음",
            "view_count": 350_000,
            "like_count": 3_100,
            "comment_count": 18,
            "duration_seconds": 45,
            "published_at": "2026-11-20T09:00:00Z",
        },
        {
            "video_id": "real_creator",
            "title": "직접 써보고 고른 데일리 스킨케어 추천템 3가지",
            "description": "민감성 피부 기준 3개월 직접 사용 후기입니다.",
            "channel_id": "ch_real",
            "channel_name": "뷰티크리에이터 지수",
            "view_count": 180_000,
            "like_count": 7_560,
            "comment_count": 310,
            "duration_seconds": 52,
            "published_at": "2026-11-18T09:00:00Z",
        },
    ]
    mock_meta = {
        "ch_spam": {"subscriber_count": 2_000, "video_count": 380, "view_count": 4_000_000},
        "ch_real": {"subscriber_count": 65_000, "video_count": 95, "view_count": 12_000_000},
    }

    with patch("backend.agents.trend.agent.fetch_channel_metadata", return_value=mock_meta), patch.object(
        GraphConfig, "has_youtube_key", new_callable=PropertyMock, return_value=True
    ):
        ranked = _enrich_quality_metrics(videos)

    assert ranked[0]["video_id"] == "real_creator"
    assert ranked[0]["quant_quality_score"] > ranked[1]["quant_quality_score"] + 25.0
    assert ranked[1]["clipfarm_penalty"] >= 45.0


def test_filter_clipfarm_candidates_excludes_spam_in_trending_mode_only() -> None:
    pool = [
        {"video_id": f"clean_{i}", "clipfarm_penalty": 0.0, "quant_quality_score": 80.0 - i}
        for i in range(5)
    ] + [
        {"video_id": "spam_a", "clipfarm_penalty": 42.0, "quant_quality_score": 60.0},
        {"video_id": "spam_b", "clipfarm_penalty": 30.0, "quant_quality_score": 55.0},
    ]

    trending_out = _filter_clipfarm_candidates(pool, max_results=4, mode="trending")
    assert all(v["video_id"].startswith("clean_") for v in trending_out)

    creator_out = _filter_clipfarm_candidates(pool, max_results=4, mode="creator")
    assert len(creator_out) == len(pool)


def test_build_creator_friendly_query_preserves_gender_and_adds_creator_suffix() -> None:
    q_fashion = _build_creator_friendly_query("남성 패션", "겨울 아우터", "male")
    assert "남자" in q_fashion
    assert "코디 하울" in q_fashion

    q_it = _build_creator_friendly_query("IT·테크 리뷰", "아이폰 17", None)
    assert "솔직 리뷰" in q_it

    q_game = _build_creator_friendly_query("게임", "신작", None)
    assert "플레이 리뷰" in q_game


def test_run_trend_agent_fills_shortfall_up_to_requested_max_results() -> None:
    from backend.agents.trend.agent import run_trend_agent
    from backend.schemas.discovery import VideoCandidate

    def _raw(vid: str, ch: str) -> dict:
        return {
            "video_id": vid,
            "url": f"https://www.youtube.com/watch?v={vid}",
            "title": f"직접 리뷰 {vid}",
            "channel_id": f"cid_{ch}",
            "channel_name": ch,
            "view_count": 120_000,
            "like_count": 4_200,
            "comment_count": 150,
            "duration_seconds": 45,
            "published_at": "2026-11-20T09:00:00Z",
            "description": "직접 사용 리뷰",
        }

    def _cand(vid: str, ch: str) -> VideoCandidate:
        return VideoCandidate(
            video_id=vid,
            url=f"https://www.youtube.com/watch?v={vid}",
            title=f"직접 리뷰 {vid}",
            channel_name=ch,
            quality_score=85,
            reason="오리지널 크리에이터 리뷰",
            trend_keywords=["리뷰"],
        )

    search_calls: list[str] = []

    def fake_search(**kwargs):
        q = kwargs["query"]
        search_calls.append(q)
        if len(search_calls) == 1:
            return True, [_raw(f"v{i}", f"ch{i}") for i in range(1, 4)]
        return True, [_raw(f"v{i}", f"ch{i}") for i in range(4, 7)]

    def fake_rank(raw_videos, *, evaluated_ids_out=None, max_results=5, **_kwargs):
        if evaluated_ids_out is not None:
            for v in raw_videos:
                evaluated_ids_out.add(v["video_id"])
        return [_cand(v["video_id"], v["channel_name"]) for v in raw_videos[:max_results]]

    with patch.object(GraphConfig, "has_youtube_key", new_callable=PropertyMock, return_value=True), patch(
        "backend.agents.trend.agent._search_candidates", side_effect=fake_search
    ), patch("backend.agents.trend.agent.fetch_channel_metadata", return_value={}), patch(
        "backend.agents.trend.agent._rank_and_filter_with_llm", side_effect=fake_rank
    ):
        resp = run_trend_agent(
            category="IT 리뷰",
            user_topic="아이폰 꿀팁",
            max_results=5,
            video_format="shorts",
        )

    assert len(resp.videos) == 5
    assert len(search_calls) == 2
    assert len({v.video_id for v in resp.videos}) == 5


def test_post_api_recommend_allows_omitting_category_for_benchmark_creator() -> None:
    from fastapi.testclient import TestClient
    from backend.app.main import app

    client = TestClient(app)

    with patch.object(GraphConfig, "has_youtube_key", new_callable=PropertyMock, return_value=False):
        resp_no_cat = client.post(
            "/api/recommend",
            json={
                "video_format": "shorts",
                "benchmark_creator": "잇섭",
                "max_results": 4,
            },
        )
        assert resp_no_cat.status_code == 200, resp_no_cat.text
        data_no_cat = resp_no_cat.json()
        assert data_no_cat["mode"] == "creator"
        assert data_no_cat["category"] == ""
        assert data_no_cat["benchmark_creator"] == "잇섭"
        assert len(data_no_cat["videos"]) == 4

        resp_with_cat = client.post(
            "/api/recommend",
            json={
                "category": "IT 리뷰",
                "video_format": "shorts",
                "benchmark_creator": "잇섭",
                "max_results": 4,
            },
        )
        assert resp_with_cat.status_code == 200, resp_with_cat.text
        assert resp_with_cat.json()["category"] == "IT 리뷰"

    resp_empty = client.post(
        "/api/recommend",
        json={"video_format": "shorts", "max_results": 4},
    )
    assert resp_empty.status_code == 422
