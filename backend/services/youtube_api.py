"""YouTube Data API v3 래퍼 (영상 검색, 채널 조회, 인기 댓글 수집)."""

from __future__ import annotations

import re
from typing import Any, Optional

import httpx

from backend.graph.config import config

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"

_DURATION_RE = re.compile(
    r"^PT(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?$"
)


class YouTubeAPIError(RuntimeError):
    """YouTube Data API v3 호출 실패 예외."""


def parse_iso8601_duration(duration: Optional[str]) -> Optional[int]:
    """ISO 8601 영상 길이(예: PT4M13S)를 초 단위 정수로 변환합니다."""
    if not duration:
        return None
    match = _DURATION_RE.match(duration)
    if not match:
        return None
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    seconds = int(match.group("seconds") or 0)
    return hours * 3600 + minutes * 60 + seconds


def _require_api_key() -> str:
    if not config.has_youtube_key or not config.youtube_api_key:
        raise YouTubeAPIError("YOUTUBE_API_KEY가 설정되어 있지 않습니다.")
    return config.youtube_api_key


def _fetch_video_details(client: httpx.Client, api_key: str, video_ids: list[str]) -> dict[str, dict[str, Any]]:
    """영상 ID 목록에 대한 조회수·길이·썸네일 상세 정보를 일괄 조회합니다."""
    if not video_ids:
        return {}
    resp = client.get(
        f"{YOUTUBE_API_BASE}/videos",
        params={
            "key": api_key,
            "part": "snippet,contentDetails,statistics",
            "id": ",".join(video_ids),
        },
        timeout=15.0,
    )
    resp.raise_for_status()
    data = resp.json()
    details: dict[str, dict[str, Any]] = {}
    for item in data.get("items", []):
        vid = item.get("id")
        if vid:
            details[vid] = item
    return details


def _normalize_video_item(video_id: str, snippet: dict[str, Any], detail: Optional[dict[str, Any]]) -> dict[str, Any]:
    detail_snippet = (detail or {}).get("snippet", snippet)
    statistics = (detail or {}).get("statistics", {})
    content_details = (detail or {}).get("contentDetails", {})
    thumbnails = detail_snippet.get("thumbnails", {})
    thumb = (
        thumbnails.get("high", {}).get("url")
        or thumbnails.get("medium", {}).get("url")
        or thumbnails.get("default", {}).get("url")
        or f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    )
    view_count_raw = statistics.get("viewCount")
    view_count = int(view_count_raw) if view_count_raw and str(view_count_raw).isdigit() else None
    like_count_raw = statistics.get("likeCount")
    like_count = int(like_count_raw) if like_count_raw and str(like_count_raw).isdigit() else None
    comment_count_raw = statistics.get("commentCount")
    comment_count = int(comment_count_raw) if comment_count_raw and str(comment_count_raw).isdigit() else None

    return {
        "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "title": detail_snippet.get("title", ""),
        "channel_name": detail_snippet.get("channelTitle", ""),
        "thumbnail_url": thumb,
        "published_at": detail_snippet.get("publishedAt"),
        "view_count": view_count,
        "like_count": like_count,
        "comment_count": comment_count,
        "duration_seconds": parse_iso8601_duration(content_details.get("duration")),
        "description": (detail_snippet.get("description") or "")[:300],
    }


def search_trending_videos(
    category: str,
    user_topic: Optional[str] = None,
    max_results: int = 5,
) -> list[dict[str, Any]]:
    """카테고리(및 주제) 기반 인기 YouTube 영상을 검색합니다."""
    api_key = _require_api_key()
    query = f"{category} {user_topic}".strip() if user_topic else category

    try:
        with httpx.Client() as client:
            resp = client.get(
                f"{YOUTUBE_API_BASE}/search",
                params={
                    "key": api_key,
                    "part": "snippet",
                    "type": "video",
                    "q": query,
                    "order": "viewCount",
                    "regionCode": "KR",
                    "relevanceLanguage": "ko",
                    "maxResults": max(1, min(max_results, 10)),
                },
                timeout=15.0,
            )
            resp.raise_for_status()
            items = resp.json().get("items", [])
            video_ids = [
                item["id"]["videoId"]
                for item in items
                if item.get("id", {}).get("videoId")
            ]
            details = _fetch_video_details(client, api_key, video_ids)

            results: list[dict[str, Any]] = []
            for item in items:
                vid = item.get("id", {}).get("videoId")
                if not vid:
                    continue
                results.append(_normalize_video_item(vid, item.get("snippet", {}), details.get(vid)))
            return results
    except httpx.HTTPError as exc:
        raise YouTubeAPIError(f"YouTube 급상승 영상 검색 실패: {exc}") from exc


def get_creator_videos(
    creator_name: str,
    category: Optional[str] = None,
    max_results: int = 5,
) -> list[dict[str, Any]]:
    """특정 크리에이터의 채널을 찾아 인기/주요 영상을 조회합니다."""
    api_key = _require_api_key()

    try:
        with httpx.Client() as client:
            channel_resp = client.get(
                f"{YOUTUBE_API_BASE}/search",
                params={
                    "key": api_key,
                    "part": "snippet",
                    "type": "channel",
                    "q": creator_name,
                    "maxResults": 1,
                },
                timeout=15.0,
            )
            channel_resp.raise_for_status()
            channel_items = channel_resp.json().get("items", [])
            channel_id = (
                channel_items[0].get("id", {}).get("channelId")
                if channel_items
                else None
            )

            search_params: dict[str, Any] = {
                "key": api_key,
                "part": "snippet",
                "type": "video",
                "order": "viewCount",
                "maxResults": max(1, min(max_results, 10)),
            }
            if channel_id:
                search_params["channelId"] = channel_id
                if category:
                    search_params["q"] = category
            else:
                search_params["q"] = f"{creator_name} {category or ''}".strip()

            resp = client.get(
                f"{YOUTUBE_API_BASE}/search",
                params=search_params,
                timeout=15.0,
            )
            resp.raise_for_status()
            items = resp.json().get("items", [])
            video_ids = [
                item["id"]["videoId"]
                for item in items
                if item.get("id", {}).get("videoId")
            ]
            details = _fetch_video_details(client, api_key, video_ids)

            return [
                _normalize_video_item(
                    item["id"]["videoId"],
                    item.get("snippet", {}),
                    details.get(item["id"]["videoId"]),
                )
                for item in items
                if item.get("id", {}).get("videoId")
            ]
    except httpx.HTTPError as exc:
        raise YouTubeAPIError(f"크리에이터 영상 조회 실패: {exc}") from exc


def fetch_top_comments(video_id: str, max_results: int = 20) -> list[dict[str, Any]]:
    """영상의 인기 댓글(관련도순)을 수집합니다."""
    api_key = _require_api_key()
    try:
        with httpx.Client() as client:
            resp = client.get(
                f"{YOUTUBE_API_BASE}/commentThreads",
                params={
                    "key": api_key,
                    "part": "snippet",
                    "videoId": video_id,
                    "order": "relevance",
                    "textFormat": "plainText",
                    "maxResults": max(1, min(max_results, 50)),
                },
                timeout=15.0,
            )
            resp.raise_for_status()
            comments: list[dict[str, Any]] = []
            for item in resp.json().get("items", []):
                top = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
                text = (top.get("textDisplay") or "").strip()
                if not text:
                    continue
                comments.append(
                    {
                        "author": top.get("authorDisplayName", "익명"),
                        "text": text[:400],
                        "like_count": int(top.get("likeCount", 0)),
                        "published_at": top.get("publishedAt"),
                    }
                )
            return comments
    except httpx.HTTPError as exc:
        raise YouTubeAPIError(f"인기 댓글 수집 실패: {exc}") from exc
