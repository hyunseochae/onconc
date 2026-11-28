"""search_trending_videos, get_creator_videos 툴 래퍼 (Trend Agent용)."""

from __future__ import annotations

from typing import Any, Optional

from langchain_core.tools import tool

from backend.services.youtube_api import (
    YouTubeAPIError,
    get_creator_videos,
    search_trending_videos,
)


@tool
def search_trending_videos_tool(
    category: str,
    user_topic: Optional[str] = None,
    max_results: int = 12,
    raw_query: Optional[str] = None,
    video_duration: Optional[str] = None,
    published_after: Optional[str] = None,
    order: str = "relevance",
) -> dict[str, Any]:
    """카테고리(및 선택적 주제)를 기준으로 YouTube 관련 인기 영상을 검색합니다."""
    try:
        videos = search_trending_videos(
            category=category,
            user_topic=user_topic,
            max_results=max_results,
            raw_query=raw_query,
            video_duration=video_duration,
            published_after=published_after,
            order=order,
        )
        return {
            "ok": True,
            "mode": "trending",
            "count": len(videos),
            "videos": videos,
        }
    except YouTubeAPIError as exc:
        return {
            "ok": False,
            "error": str(exc),
            "hint": "YOUTUBE_API_KEY 설정을 확인하거나 Mock 추천 결과를 반환하세요.",
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": f"예기치 않은 검색 오류: {exc}",
            "hint": "검색어를 단순화하거나 Mock fallback을 사용하세요.",
        }


@tool
def get_creator_videos_tool(
    creator_name: str,
    category: Optional[str] = None,
    max_results: int = 5,
    video_duration: Optional[str] = None,
) -> dict[str, Any]:
    """지정한 벤치마킹 크리에이터 채널의 대표/인기 영상을 조회합니다."""
    try:
        videos = get_creator_videos(
            creator_name=creator_name,
            category=category,
            max_results=max_results,
            video_duration=video_duration,
        )
        return {
            "ok": True,
            "mode": "creator",
            "count": len(videos),
            "videos": videos,
        }
    except YouTubeAPIError as exc:
        return {
            "ok": False,
            "error": str(exc),
            "hint": "YOUTUBE_API_KEY 설정 또는 채널명을 확인하세요.",
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": f"크리에이터 영상 조회 오류: {exc}",
            "hint": "채널명을 다시 확인하거나 Mock fallback을 사용하세요.",
        }
