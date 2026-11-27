"""1~3번 YouTube Trend Agent: YouTube 검색 툴 연동 및 벤치마킹 영상 추천 에이전트.

[팀원 커스터마이징 가이드]
- 기존 디렉토리(backend/agents/trend/)를 유지하면서 YouTube Trend Agent 역할을 담당합니다.
- 검색 전략 변경, LangGraph create_react_agent 툴콜링 고도화, 자체 랭킹 점수 로직 추가 등을
  이 파일에서 자유롭게 구현하세요.
- 단, run_youtube_trend_agent() / run_trend_agent()가 RecommendResponse를 반환하는 계약만 유지하면
  전체 웹 앱과 그대로 호환됩니다.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from pydantic import BaseModel, Field

from backend.agents.trend.prompts import TREND_SYSTEM_PROMPT, TREND_USER_PROMPT_TEMPLATE
from backend.graph.config import config
from backend.schemas.discovery import RecommendResponse, VideoCandidate
from backend.tools.discovery_tools import (
    get_creator_videos_tool,
    search_trending_videos_tool,
)


class _VideoReasonItem(BaseModel):
    video_id: str
    reason: str
    trend_keywords: list[str] = Field(default_factory=list)


class _VideoReasonsBatch(BaseModel):
    items: list[_VideoReasonItem] = Field(default_factory=list)


def _build_mock_candidates(
    category: str,
    benchmark_creator: Optional[str],
    user_topic: Optional[str],
    max_results: int,
) -> list[VideoCandidate]:
    """API 키 미설정 또는 검색 실패 시 즉시 E2E 테스트 가능한 샘플 추천 목록을 생성합니다."""
    creator_label = benchmark_creator or f"{category} 대표 크리에이터"
    topic_label = user_topic or f"{category} 핵심 트렌드"

    samples = [
        VideoCandidate(
            video_id="dQw4w9WgXcQ",
            url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            title=f"[{category}] {topic_label} — 3분 만에 끝내는 현실 가이드",
            channel_name=creator_label,
            thumbnail_url="https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg",
            published_at="2026-10-15T09:00:00Z",
            view_count=482000,
            duration_seconds=312,
            reason=f"초반 10초 안에 결론을 선공개해 이탈률을 낮추는 구조로, '{topic_label}' 주제에 바로 응용하기 좋습니다.",
            trend_keywords=[category, "초반훅", "요약포맷"],
        ),
        VideoCandidate(
            video_id="jNQXAC9IVRw",
            url="https://www.youtube.com/watch?v=jNQXAC9IVRw",
            title=f"직접 써보고 비교한 {category} TOP 3 (장단점 솔직 리뷰)",
            channel_name=f"{creator_label} LAB" if not benchmark_creator else benchmark_creator,
            thumbnail_url="https://i.ytimg.com/vi/jNQXAC9IVRw/hqdefault.jpg",
            published_at="2026-10-28T11:30:00Z",
            view_count=319500,
            duration_seconds=445,
            reason="비교 실험형 구성과 자막 템포가 우수하며, 협찬/표시광고 및 비교 표현 리스크 점검 연습에도 적합합니다.",
            trend_keywords=[category, "비교리뷰", "솔직후기"],
        ),
        VideoCandidate(
            video_id="aqz-KE-bpKQ",
            url="https://www.youtube.com/watch?v=aqz-KE-bpKQ",
            title=f"초보자가 {category}에서 가장 많이 하는 실수 5가지",
            channel_name="트렌드인사이트 TV" if not benchmark_creator else benchmark_creator,
            thumbnail_url="https://i.ytimg.com/vi/aqz-KE-bpKQ/hqdefault.jpg",
            published_at="2026-11-05T14:00:00Z",
            view_count=224800,
            duration_seconds=380,
            reason="문제 제기 → 오해 교정 → 체크리스트 정리 흐름이 명확해 시청 지속 시간과 댓글 참여가 높은 포맷입니다.",
            trend_keywords=[category, "실수방지", "체크리스트"],
        ),
        VideoCandidate(
            video_id="M7lc1UVf-VE",
            url="https://www.youtube.com/watch?v=M7lc1UVf-VE",
            title=f"요즘 {category} 판도 바뀐 이유? 실제 데이터로 검증해봤습니다",
            channel_name="크리에이터 스튜디오" if not benchmark_creator else benchmark_creator,
            thumbnail_url="https://i.ytimg.com/vi/M7lc1UVf-VE/hqdefault.jpg",
            published_at="2026-11-12T08:15:00Z",
            view_count=178400,
            duration_seconds=510,
            reason="근거 자료 화면 인서트와 빠른 B-roll 전환이 돋보여 정보성 채널 벤치마킹 레퍼런스로 적합합니다.",
            trend_keywords=[category, "데이터검증", "정보형"],
        ),
    ]
    return samples[: max(1, min(max_results, len(samples)))]


def _enrich_with_llm(
    raw_videos: list[dict[str, Any]],
    category: str,
    benchmark_creator: Optional[str],
    user_topic: Optional[str],
    mode: str,
    max_results: int,
) -> Optional[RecommendResponse]:
    """검색된 실제 YouTube 영상 목록에 대해 경량 JSON(reason·keywords만)으로 빠르게 추천 이유를 생성합니다."""
    if not config.has_openai_key:
        return None

    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI

        llm = ChatOpenAI(
            model=config.llm_model,
            api_key=config.openai_api_key,
            temperature=0.3,
        ).with_structured_output(_VideoReasonsBatch)

        compact_videos = [
            {
                "video_id": v["video_id"],
                "title": v["title"],
                "channel_name": v["channel_name"],
                "view_count": v.get("view_count"),
                "duration_seconds": v.get("duration_seconds"),
            }
            for v in raw_videos[:max_results]
        ]

        user_prompt = TREND_USER_PROMPT_TEMPLATE.format(
            category=category,
            benchmark_creator=benchmark_creator or "미지정 (카테고리 급상승 탐색)",
            user_topic=user_topic or "미지정",
            mode=mode,
            max_results=max_results,
            raw_videos_json=json.dumps(compact_videos, ensure_ascii=False),
        )
        batch = llm.invoke(
            [
                SystemMessage(content=TREND_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ]
        )
        if not isinstance(batch, _VideoReasonsBatch):
            return None

        reason_map = {item.video_id: item for item in batch.items}
        candidates: list[VideoCandidate] = []
        for v in raw_videos[:max_results]:
            enriched = reason_map.get(v["video_id"])
            candidates.append(
                VideoCandidate(
                    video_id=v["video_id"],
                    url=v["url"],
                    title=v["title"],
                    channel_name=v["channel_name"],
                    thumbnail_url=v.get("thumbnail_url"),
                    published_at=v.get("published_at"),
                    view_count=v.get("view_count"),
                    duration_seconds=v.get("duration_seconds"),
                    reason=(
                        enriched.reason
                        if enriched and enriched.reason
                        else f"'{category}' 카테고리에서 높은 반응을 얻고 있는 레퍼런스 영상입니다."
                    ),
                    trend_keywords=(
                        enriched.trend_keywords
                        if enriched and enriched.trend_keywords
                        else [kw for kw in [category, user_topic] if kw]
                    ),
                )
            )
        return RecommendResponse(
            category=category,
            benchmark_creator=benchmark_creator,
            user_topic=user_topic,
            mode="creator" if mode == "creator" else "trending",
            is_mock=False,
            videos=candidates,
        )
    except Exception:
        return None


def run_trend_agent(
    category: str,
    benchmark_creator: Optional[str] = None,
    user_topic: Optional[str] = None,
    max_results: int = 5,
) -> RecommendResponse:
    """1~2단계 Trend Agent 실행 진입점."""
    mode = "creator" if (benchmark_creator and benchmark_creator.strip()) else "trending"

    if mode == "creator":
        tool_result = get_creator_videos_tool.invoke(
            {
                "creator_name": benchmark_creator.strip(),
                "category": category,
                "max_results": max_results,
            }
        )
    else:
        tool_result = search_trending_videos_tool.invoke(
            {
                "category": category,
                "user_topic": user_topic,
                "max_results": max_results,
            }
        )

    raw_videos: list[dict[str, Any]] = tool_result.get("videos", []) if tool_result.get("ok") else []

    if raw_videos:
        llm_enriched = _enrich_with_llm(
            raw_videos=raw_videos,
            category=category,
            benchmark_creator=benchmark_creator,
            user_topic=user_topic,
            mode=mode,
            max_results=max_results,
        )
        if llm_enriched is not None:
            return llm_enriched

        # OpenAI 키가 없어도 실제 YouTube 검색 결과는 그대로 반환
        candidates = [
            VideoCandidate(
                video_id=v["video_id"],
                url=v["url"],
                title=v["title"],
                channel_name=v["channel_name"],
                thumbnail_url=v.get("thumbnail_url"),
                published_at=v.get("published_at"),
                view_count=v.get("view_count"),
                duration_seconds=v.get("duration_seconds"),
                reason=(
                    f"'{benchmark_creator}' 채널의 대표 인기 영상으로 포맷·화법 벤치마킹에 적합합니다."
                    if mode == "creator"
                    else f"'{category}' 카테고리에서 높은 조회수를 기록 중인 레퍼런스 영상입니다."
                ),
                trend_keywords=[kw for kw in [category, user_topic] if kw],
            )
            for v in raw_videos[:max_results]
        ]
        return RecommendResponse(
            category=category,
            benchmark_creator=benchmark_creator,
            user_topic=user_topic,
            mode=mode,
            is_mock=False,
            videos=candidates,
        )

    # YouTube API 키가 없거나 검색 실패 시 Mock 결과로 안전하게 fallback
    return RecommendResponse(
        category=category,
        benchmark_creator=benchmark_creator,
        user_topic=user_topic,
        mode=mode,
        is_mock=True,
        videos=_build_mock_candidates(category, benchmark_creator, user_topic, max_results),
    )


# 명확한 역할 구분을 위한 YouTube Trend Agent 별칭 (기존 run_trend_agent 호환 유지)
run_youtube_trend_agent = run_trend_agent
