"""YouTube Data API v3 래퍼 (영상 검색, 채널 조회, 인기 댓글 수집)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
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
        "channel_id": detail_snippet.get("channelId"),
        "channel_name": detail_snippet.get("channelTitle", ""),
        "thumbnail_url": thumb,
        "published_at": detail_snippet.get("publishedAt"),
        "view_count": view_count,
        "like_count": like_count,
        "comment_count": comment_count,
        "duration_seconds": parse_iso8601_duration(content_details.get("duration")),
        "description": (detail_snippet.get("description") or "")[:500],
    }


_STOPWORDS = {
    "초보자가", "초보자", "가장", "많이", "하는", "후회하는", "요즘", "최근", "현실",
    "가이드", "방법", "정리", "요약", "추천", "완벽", "핵심", "알면", "끝나는",
    "top", "top3", "top5", "3가지", "5가지", "vs", "이유", "판도", "바뀐", "위한",
}


def build_clean_youtube_query(
    category: str,
    user_topic: Optional[str] = None,
    max_tokens: int = 4,
) -> str:
    """긴 문장형 주제를 YouTube 검색 적중률이 높은 2~4단어 핵심 쿼리로 정제합니다."""
    raw = (user_topic or "").strip()
    cat = (category or "").strip()

    if raw:
        cleaned = re.sub(r"[^\w가-힣\s]", " ", raw)
        tokens = [
            tok for tok in cleaned.split()
            if len(tok) >= 2 and tok.lower() not in _STOPWORDS
        ]
        # 주제가 이미 2단어 이상 구체적이면 불필요한 카테고리 접두사를 억지로 붙이지 않음
        if len(tokens) >= 2:
            deduped: list[str] = []
            for tok in tokens:
                if tok.lower() not in {t.lower() for t in deduped}:
                    deduped.append(tok)
            return " ".join(deduped[:max_tokens])

        base_tokens = tokens or [raw]
        cat_tokens = [t for t in re.sub(r"[^\w가-힣\s]", " ", cat).split() if len(t) >= 2]
        merged = base_tokens + [t for t in cat_tokens if t.lower() not in {b.lower() for b in base_tokens}]
        return " ".join(merged[:max_tokens]).strip()

    return re.sub(r"[/·]", " ", cat).strip()


def search_trending_videos(
    category: str,
    user_topic: Optional[str] = None,
    max_results: int = 12,
    raw_query: Optional[str] = None,
    published_after: Optional[str] = None,
    order: str = "relevance",
    video_duration: Optional[str] = None,
) -> list[dict[str, Any]]:
    """카테고리(및 주제)와 관련도 높은 YouTube 영상을 검색합니다 (published_after, video_duration 필터 지원)."""
    api_key = _require_api_key()
    query = (raw_query or "").strip() or build_clean_youtube_query(category, user_topic)
    if not query:
        return []

    params: dict[str, Any] = {
        "key": api_key,
        "part": "snippet",
        "type": "video",
        "q": query,
        "order": order,
        "regionCode": "KR",
        "relevanceLanguage": "ko",
        "maxResults": max(1, min(max_results, 20)),
    }
    if published_after:
        params["publishedAfter"] = published_after
    if video_duration in {"short", "medium", "long"}:
        params["videoDuration"] = video_duration

    try:
        with httpx.Client() as client:
            resp = client.get(
                f"{YOUTUBE_API_BASE}/search",
                params=params,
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
        raise YouTubeAPIError(f"YouTube 관련 영상 검색 실패: {exc}") from exc


def fetch_kr_most_popular_videos(
    max_results: int = 12,
    video_category_id: Optional[str] = None,
) -> list[dict[str, Any]]:
    """한국 YouTube 실시간 인기 급상승(mostPopular) 영상 목록을 조회합니다 (카테고리 ID 필터 지원)."""
    api_key = _require_api_key()
    params: dict[str, Any] = {
        "key": api_key,
        "part": "snippet,contentDetails,statistics",
        "chart": "mostPopular",
        "regionCode": "KR",
        "maxResults": max(1, min(max_results, 25)),
    }
    if video_category_id:
        params["videoCategoryId"] = video_category_id

    try:
        with httpx.Client() as client:
            resp = client.get(
                f"{YOUTUBE_API_BASE}/videos",
                params=params,
                timeout=15.0,
            )
            resp.raise_for_status()
            results: list[dict[str, Any]] = []
            for item in resp.json().get("items", []):
                vid = item.get("id")
                if not vid:
                    continue
                results.append(_normalize_video_item(vid, item.get("snippet", {}), item))
            return results
    except httpx.HTTPError as exc:
        raise YouTubeAPIError(f"YouTube 한국 인기 차트 조회 실패: {exc}") from exc


def get_creator_videos(
    creator_name: str,
    category: Optional[str] = None,
    max_results: int = 10,
    video_duration: Optional[str] = None,
) -> list[dict[str, Any]]:
    """특정 크리에이터의 채널을 찾아 대표/관련 영상을 조회합니다. 채널을 찾지 못하면 빈 목록을 반환합니다."""
    api_key = _require_api_key()
    cleaned_creator = (creator_name or "").strip()
    if not cleaned_creator:
        return []

    try:
        with httpx.Client() as client:
            channel_resp = client.get(
                f"{YOUTUBE_API_BASE}/search",
                params={
                    "key": api_key,
                    "part": "snippet",
                    "type": "channel",
                    "q": cleaned_creator,
                    "maxResults": 3,
                },
                timeout=15.0,
            )
            channel_resp.raise_for_status()
            channel_items = channel_resp.json().get("items", [])
            if not channel_items:
                return []

            # 채널명 일치 확인 (완전히 무관한 채널로 잘못 매칭되는 할루시네이션 방지)
            target_norm = re.sub(r"\s+", "", cleaned_creator).lower()
            matched_channel_id = None
            for ch in channel_items:
                ch_title = (ch.get("snippet", {}).get("title") or "").strip()
                ch_norm = re.sub(r"\s+", "", ch_title).lower()
                if target_norm in ch_norm or ch_norm in target_norm:
                    matched_channel_id = ch.get("id", {}).get("channelId")
                    break

            if not matched_channel_id:
                return []

            search_params: dict[str, Any] = {
                "key": api_key,
                "part": "snippet",
                "type": "video",
                "channelId": matched_channel_id,
                "order": "relevance" if category else "viewCount",
                "maxResults": max(1, min(max_results, 15)),
            }
            if category:
                search_params["q"] = build_clean_youtube_query(category)
            if video_duration in {"short", "medium", "long"}:
                search_params["videoDuration"] = video_duration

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


def is_youtube_shorts(video_id: str) -> Optional[bool]:
    """YouTube /shorts/{video_id} HEAD 응답으로 실제 세로형 숏츠(200) vs 가로형 일반 영상(303)을 판별합니다."""
    try:
        with httpx.Client(timeout=4.0, follow_redirects=False) as client:
            resp = client.head(
                f"https://www.youtube.com/shorts/{video_id}",
                headers={"User-Agent": "Mozilla/5.0"},
            )
        if resp.status_code == 200:
            return True
        if resp.status_code in {301, 302, 303, 307, 308}:
            return False
        return None
    except Exception:
        return None


def batch_check_youtube_shorts(video_ids: list[str]) -> dict[str, Optional[bool]]:
    """여러 video_id의 실제 세로 숏츠 여부를 병렬로 빠르게 확인합니다."""
    if not video_ids:
        return {}
    unique_ids = list(dict.fromkeys(video_ids))
    results: dict[str, Optional[bool]] = {}
    with ThreadPoolExecutor(max_workers=min(8, len(unique_ids))) as pool:
        futures = {pool.submit(is_youtube_shorts, vid): vid for vid in unique_ids}
        for fut, vid in futures.items():
            try:
                results[vid] = fut.result()
            except Exception:
                results[vid] = None
    return results


def fetch_channel_metadata(channel_ids: list[str]) -> dict[str, dict[str, Optional[int]]]:
    """여러 채널 ID의 구독자 수·총 영상 수·누적 조회수를 channels?part=statistics 단 1회 호출로 일괄 조회합니다."""
    unique_ids = [cid for cid in dict.fromkeys(channel_ids) if cid]
    if not unique_ids:
        return {}
    api_key = _require_api_key()

    def _to_int(val: Any) -> Optional[int]:
        return int(val) if val is not None and str(val).isdigit() else None

    try:
        with httpx.Client() as client:
            resp = client.get(
                f"{YOUTUBE_API_BASE}/channels",
                params={
                    "key": api_key,
                    "part": "statistics",
                    "id": ",".join(unique_ids[:50]),
                },
                timeout=12.0,
            )
            resp.raise_for_status()
            result: dict[str, dict[str, Optional[int]]] = {}
            for item in resp.json().get("items", []):
                cid = item.get("id")
                stats = item.get("statistics", {})
                if not cid:
                    continue
                sub_count = None if stats.get("hiddenSubscriberCount") else _to_int(stats.get("subscriberCount"))
                result[cid] = {
                    "subscriber_count": sub_count,
                    "video_count": _to_int(stats.get("videoCount")),
                    "view_count": _to_int(stats.get("viewCount")),
                }
            return result
    except httpx.HTTPError:
        return {}


def fetch_channel_subscriber_counts(channel_ids: list[str]) -> dict[str, Optional[int]]:
    """여러 채널 ID의 구독자 수를 channels?part=statistics 단 1회 호출로 일괄 조회합니다."""
    meta = fetch_channel_metadata(channel_ids)
    return {cid: info.get("subscriber_count") for cid, info in meta.items()}


def fetch_video_statistics(video_id: str) -> dict[str, Optional[int]]:
    """단일 영상의 최신 조회수·좋아요 수·댓글 수·길이를 YouTube Data API v3로 조회합니다."""
    api_key = _require_api_key()
    try:
        with httpx.Client() as client:
            details = _fetch_video_details(client, api_key, [video_id])
        item = details.get(video_id) or {}
        stats = item.get("statistics", {})
        content = item.get("contentDetails", {})

        def _to_int(val: Any) -> Optional[int]:
            return int(val) if val is not None and str(val).isdigit() else None

        return {
            "view_count": _to_int(stats.get("viewCount")),
            "like_count": _to_int(stats.get("likeCount")),
            "comment_count": _to_int(stats.get("commentCount")),
            "duration_seconds": parse_iso8601_duration(content.get("duration")),
        }
    except httpx.HTTPError as exc:
        raise YouTubeAPIError(f"영상 통계 조회 실패: {exc}") from exc


def fetch_top_comments(video_id: str, max_results: int = 30) -> list[dict[str, Any]]:
    """영상의 댓글을 최대 100건 수집한 뒤 좋아요 수 내림차순으로 상위 N개(기본 30개)를 반환합니다."""
    api_key = _require_api_key()
    target = max(1, min(max_results, 100))
    fetch_pool_size = min(100, max(target * 3, 60))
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
                    "maxResults": fetch_pool_size,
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
                        "text": text[:300],
                        "like_count": int(top.get("likeCount", 0)),
                        "published_at": top.get("publishedAt"),
                    }
                )
            # 좋아요 수 많은 순으로 정렬해 상위 N개 추출
            comments.sort(key=lambda c: c["like_count"], reverse=True)
            return comments[:target]
    except httpx.HTTPError as exc:
        raise YouTubeAPIError(f"인기 댓글 수집 실패: {exc}") from exc
