"""Total Trend Agent용 외부 트렌드 신호 수집 툴 (뉴스 RSS + YouTube 최신 인기 타이틀).

Pass-by-Reference 및 안전한 에러 반환 원칙: 예외를 던지지 않고 {"ok": False, ...} 형태로 반환합니다.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional
from urllib.parse import quote_plus

import httpx
from langchain_core.tools import tool

from backend.services.youtube_api import YouTubeAPIError, search_trending_videos


def _fetch_google_news_headlines(query: str, limit: int = 8) -> list[str]:
    """Google News Korea RSS에서 최신 이슈/트렌드 헤드라인을 수집합니다 (API 키 불필요)."""
    url = (
        f"https://news.google.com/rss/search?"
        f"q={quote_plus(query)}&hl=ko&gl=KR&ceid=KR:ko"
    )
    with httpx.Client(timeout=6.0, follow_redirects=True) as client:
        resp = client.get(url, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        root = ET.fromstring(resp.text)

    headlines: list[str] = []
    for item in root.findall(".//item")[:limit]:
        title = (item.findtext("title") or "").strip()
        if title:
            headlines.append(title)
    return headlines


def _fetch_youtube_signal_titles(category: str, user_topic: Optional[str], limit: int = 6) -> list[dict[str, Any]]:
    try:
        videos = search_trending_videos(
            category=category,
            user_topic=user_topic,
            max_results=limit,
        )
        return [
            {
                "title": v.get("title", ""),
                "channel": v.get("channel_name", ""),
                "views": v.get("view_count"),
            }
            for v in videos
        ]
    except YouTubeAPIError:
        return []


@tool
def fetch_total_trend_signals_tool(
    category: str,
    user_topic: Optional[str] = None,
) -> dict[str, Any]:
    """카테고리 및 관심 주제에 대한 최신 뉴스/검색 헤드라인과 YouTube 인기 영상 신호를 병렬 수집합니다."""
    try:
        query = f"{category} {user_topic or ''} 트렌드".strip()
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_news = pool.submit(_fetch_google_news_headlines, query, 8)
            f_yt = pool.submit(_fetch_youtube_signal_titles, category, user_topic, 6)

            news_headlines: list[str] = []
            try:
                news_headlines = f_news.result()
            except Exception:
                news_headlines = []

            yt_signals: list[dict[str, Any]] = []
            try:
                yt_signals = f_yt.result()
            except Exception:
                yt_signals = []

        if not news_headlines and not yt_signals:
            return {
                "ok": False,
                "error": "외부 트렌드 신호(뉴스 RSS/YouTube)를 수집하지 못했습니다.",
                "hint": "카테고리 도메인 지식 또는 Mock 트렌드 목록으로 fallback 하세요.",
            }

        return {
            "ok": True,
            "query": query,
            "news_headlines": news_headlines,
            "youtube_signals": yt_signals,
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": f"트렌드 신호 수집 중 오류: {exc}",
            "hint": "수집 가능한 범위 또는 fallback 데이터로 트렌드를 요약하세요.",
        }
