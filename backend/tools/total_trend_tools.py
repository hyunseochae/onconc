"""Total Trend Agent용 카테고리 정밀 필터링 실시간 트렌드 신호 수집 툴.

수집 원칙:
- 입력 카테고리(`category`)와 무관한 전역 잡음(과자 리뷰, 타 분야 인기 차트 등)이 섞이지 않도록
  카테고리별 도메인 검색어와 YouTube videoCategoryId를 적용해 수집합니다.
- 모든 수집 항목에 고유 ID(S1, S2, ...)와 실제 URL·지표를 부여해 근거 할루시네이션을 차단합니다.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import quote_plus

import httpx
from langchain_core.tools import tool

from backend.services.youtube_api import (
    YouTubeAPIError,
    build_clean_youtube_query,
    fetch_kr_most_popular_videos,
    search_trending_videos,
)

# 카테고리별 정밀 검색 쿼리 / YouTube videoCategoryId / 관련 키워드 매핑
_CATEGORY_PROFILES: list[tuple[tuple[str, ...], dict[str, Any]]] = [
    (
        ("it", "테크", "전자", "가젯", "컴퓨터", "스마트폰"),
        {
            "yt_queries": ["IT 테크 신제품", "전자기기 가젯 스마트폰 노트북"],
            "news_query": "IT 테크 스마트폰 노트북 가젯 AI 신제품",
            "yt_category_id": "28",  # Science & Technology
            "match_tokens": ["it", "테크", "스마트폰", "갤럭시", "아이폰", "노트북", "맥북", "애플", "삼성", "ai", "가젯", "키보드", "마우스", "태블릿", "이어폰", "cpu", "gpu", "앱", "소프트웨어", "테크"],
        },
    ),
    (
        ("먹방", "맛집", "디저트", "편의점", "신메뉴", "배달", "asmr"),
        {
            "yt_queries": ["먹방 신상 디저트", "편의점 신상 맛집 먹방"],
            "news_query": "먹방 편의점 신상 디저트 프랜차이즈 신메뉴 맛집 트렌드",
            "yt_category_id": None,
            "match_tokens": ["먹방", "맛집", "신상", "편의점", "신메뉴", "디저트", "카페", "빵", "치킨", "버거", "라면", "마라", "asmr", "배달", "프랜차이즈", "간식"],
        },
    ),
    (
        ("요리", "레시피", "집밥", "자취요리", "음식"),
        {
            "yt_queries": ["요리 레시피 인기", "초간단 집밥 자취요리"],
            "news_query": "요리 레시피 집밥 반찬 자취요리 트렌드",
            "yt_category_id": None,
            "match_tokens": ["요리", "레시피", "집밥", "자취요리", "반찬", "음식", "라면", "파스타", "김치", "국밥", "에어프라이어", "식재료"],
        },
    ),
    (
        ("남성 패션", "남자 패션", "남성 코디", "남자 코디", "남성 룩북"),
        {
            "yt_queries": ["남자 패션 코디 룩북", "남성 브랜드 아우터 하울"],
            "news_query": "남성 패션 남자 코디 브랜드 아우터 스니커즈 트렌드",
            "yt_category_id": "26",  # Howto & Style
            "match_tokens": ["남성", "남자", "패션", "코디", "룩북", "하울", "아우터", "스니커즈", "무신사", "데님", "자켓", "셔츠"],
        },
    ),
    (
        ("여성 패션", "여자 패션", "여성 코디", "여자 코디", "여성 룩북"),
        {
            "yt_queries": ["여자 패션 코디 룩북", "여성 데일리룩 하울 추천"],
            "news_query": "여성 패션 여자 코디 데일리룩 아우터 가방 트렌드",
            "yt_category_id": "26",  # Howto & Style
            "match_tokens": ["여성", "여자", "패션", "코디", "룩북", "데일리룩", "하울", "원피스", "가방", "아우터", "브랜드"],
        },
    ),
    (
        ("남성 뷰티", "남자 뷰티", "남자 화장품", "남자 메이크업", "남자 스킨케어", "남성 그루밍"),
        {
            "yt_queries": ["남자 스킨케어 올리브영 추천템", "남성 그루밍 메이크업 관리"],
            "news_query": "남성 뷰티 남자 화장품 스킨케어 올리브영 그루밍 트렌드",
            "yt_category_id": "26",  # Howto & Style
            "match_tokens": ["남성", "남자", "뷰티", "그루밍", "스킨케어", "올리브영", "화장품", "선크림", "향수", "피부관리"],
        },
    ),
    (
        ("여성 뷰티", "여자 뷰티", "여자 메이크업", "여성 화장품"),
        {
            "yt_queries": ["여자 메이크업 올리브영 추천템", "여성 스킨케어 화장품 신상"],
            "news_query": "여성 뷰티 메이크업 올리브영 화장품 스킨케어 트렌드",
            "yt_category_id": "26",  # Howto & Style
            "match_tokens": ["여성", "여자", "뷰티", "메이크업", "화장품", "올리브영", "스킨케어", "립", "블러셔", "쿠션", "향수"],
        },
    ),
    (
        ("뷰티", "화장품", "메이크업", "스킨케어", "올리브영", "향수"),
        {
            "yt_queries": ["뷰티 메이크업 추천템", "올리브영 스킨케어 화장품 신상"],
            "news_query": "뷰티 화장품 메이크업 스킨케어 올리브영 트렌드",
            "yt_category_id": "26",  # Howto & Style
            "match_tokens": ["뷰티", "화장품", "메이크업", "스킨케어", "올리브영", "향수", "선크림", "립", "쿠션", "블러셔", "파운데이션"],
        },
    ),
    (
        ("패션", "코디", "룩북", "스타일링", "의류", "신발", "스트릿"),
        {
            "yt_queries": ["패션 코디 룩북", "신상 브랜드 패션 하울"],
            "news_query": "패션 코디 브랜드 신상 아우터 스니커즈 패션 트렌드",
            "yt_category_id": "26",  # Howto & Style
            "match_tokens": ["패션", "코디", "룩북", "하울", "아우터", "신발", "스니커즈", "가방", "브랜드", "무신사", "데님", "스타일링"],
        },
    ),
    (
        ("재테크", "경제", "주식", "투자", "부동산", "금융"),
        {
            "yt_queries": ["재테크 투자 경제", "주식 ETF 부동산 전망"],
            "news_query": "재테크 주식 금리 환율 부동산 경제 트렌드",
            "yt_category_id": None,
            "match_tokens": ["재테크", "경제", "주식", "투자", "금리", "환율", "부동산", "etf", "적금", "배당", "연금", "코인", "절세"],
        },
    ),
    (
        ("운동", "건강", "헬스", "다이어트", "피트니스"),
        {
            "yt_queries": ["헬스 운동 루틴", "다이어트 건강 식단"],
            "news_query": "헬스 운동 다이어트 러닝 건강 트렌드",
            "yt_category_id": "17",  # Sports
            "match_tokens": ["운동", "헬스", "다이어트", "러닝", "식단", "근육", "스트레칭", "건강", "필라테스", "단백질", "혈당"],
        },
    ),
    (
        ("여행", "해외여행", "국내여행", "캠핑", "호캉스", "트래블"),
        {
            "yt_queries": ["해외여행 추천 브이로그", "국내여행 핫플 숙소"],
            "news_query": "해외여행 국내여행 항공권 숙소 여행 트렌드",
            "yt_category_id": "19",  # Travel & Events
            "match_tokens": ["여행", "해외여행", "국내여행", "일본", "도쿄", "오사카", "제주", "유럽", "동남아", "항공권", "호텔", "호캉스", "숙소", "캠핑", "관광", "트래블", "공항", "면세점"],
        },
    ),
    (
        ("브이로그", "일상", "루틴"),
        {
            "yt_queries": ["일상 브이로그 루틴", "직장인 자취 브이로그"],
            "news_query": "라이프스타일 일상 루틴 브이로그 트렌드",
            "yt_category_id": "22",  # People & Blogs
            "match_tokens": ["브이로그", "vlog", "일상", "루틴", "자취", "직장인", "카페", "인테리어", "살림"],
        },
    ),
    (
        ("게임", "e스포츠"),
        {
            "yt_queries": ["신작 게임 리뷰", "인기 게임 공략"],
            "news_query": "신작 게임 출시 패치 트렌드",
            "yt_category_id": "20",  # Gaming
            "match_tokens": ["게임", "신작", "스팀", "롤", "발로란트", "플스", "닌텐도", "gta", "패치"],
        },
    ),
]


def _resolve_category_profile(category: str, user_topic: Optional[str]) -> dict[str, Any]:
    cat_lower = (category or "").lower()
    topic_lower = (user_topic or "").lower()

    # 세부 주제(user_topic)가 먹방/요리/뷰티/패션 등 하위 분야를 명확히 지정하면 해당 프로필을 우선 적용
    if topic_lower:
        if "먹방" in topic_lower and "요리" not in topic_lower:
            for triggers, profile in _CATEGORY_PROFILES:
                if "먹방" in triggers:
                    return profile
        if ("요리" in topic_lower or "레시피" in topic_lower) and "먹방" not in topic_lower:
            for triggers, profile in _CATEGORY_PROFILES:
                if "요리" in triggers:
                    return profile
        if ("패션" in topic_lower or "코디" in topic_lower or "룩북" in topic_lower) and "뷰티" not in topic_lower:
            for triggers, profile in _CATEGORY_PROFILES:
                if "패션" in triggers:
                    return profile
        if ("뷰티" in topic_lower or "메이크업" in topic_lower or "화장품" in topic_lower) and "패션" not in topic_lower:
            for triggers, profile in _CATEGORY_PROFILES:
                if "뷰티" in triggers:
                    return profile

    # "요리/먹방", "뷰티/패션"처럼 둘 다 포함된 복합 카테고리는 두 분야를 반반씩 균형 수집
    if "요리" in cat_lower and "먹방" in cat_lower:
        return {
            "yt_queries": ["먹방 신상 맛집", "요리 레시피 인기"],
            "news_query": "먹방 편의점 신상 신메뉴 요리 레시피 트렌드",
            "yt_category_id": None,
            "match_tokens": ["먹방", "맛집", "신상", "편의점", "신메뉴", "디저트", "요리", "레시피", "집밥", "라면", "치킨", "카페"],
        }
    if "뷰티" in cat_lower and "패션" in cat_lower:
        return {
            "yt_queries": ["뷰티 메이크업 추천템", "패션 코디 룩북"],
            "news_query": "뷰티 화장품 메이크업 패션 코디 트렌드",
            "yt_category_id": "26",
            "match_tokens": ["뷰티", "화장품", "메이크업", "올리브영", "패션", "코디", "룩북", "하울", "스니커즈"],
        }

    for triggers, profile in _CATEGORY_PROFILES:
        if any(t in cat_lower for t in triggers):
            return profile

    base = build_clean_youtube_query(category, user_topic, max_tokens=3) or category.strip()
    tokens = [t.lower() for t in base.split() if len(t) >= 2]
    return {
        "yt_queries": [base],
        "news_query": base,
        "yt_category_id": None,
        "match_tokens": tokens,
    }


def _format_views_kr(views: Optional[int]) -> str:
    if views is None:
        return ""
    if views >= 10000:
        return f"조회수 {views / 10000:.1f}만회"
    return f"조회수 {views:,}회"


def _format_published_ago(published_at: Optional[str]) -> str:
    if not published_at:
        return ""
    try:
        dt = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
        days = max(0, (datetime.now(timezone.utc) - dt).days)
        if days == 0:
            return "오늘"
        return f"{days}일 전"
    except Exception:
        return published_at[:10]


def _fetch_google_news_headlines(query: str, limit: int = 8) -> list[dict[str, Any]]:
    """Google News Korea RSS에서 최근 14일 카테고리 관련 기사(제목·링크·발행일)를 수집합니다."""
    rss_query = f"{query} when:14d"
    url = (
        f"https://news.google.com/rss/search?"
        f"q={quote_plus(rss_query)}&hl=ko&gl=KR&ceid=KR:ko"
    )
    with httpx.Client(timeout=6.0, follow_redirects=True) as client:
        resp = client.get(url, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        root = ET.fromstring(resp.text)

    items: list[dict[str, Any]] = []
    for item in root.findall(".//item")[:limit]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip() or None
        pub_date = (item.findtext("pubDate") or "").strip()
        metric = f"최근 14일 기사 · {pub_date[:16]}" if pub_date else "최근 14일 기사"
        if title:
            items.append(
                {
                    "source_type": "google_news",
                    "title": title,
                    "url": link,
                    "metric": metric,
                }
            )
    return items


def _fetch_google_trends_kr(match_tokens: list[str], limit: int = 6) -> list[dict[str, Any]]:
    """Google Trends 한국 실시간 급상승 검색어 중 입력 카테고리와 관련 있는 항목만 필터링해 수집합니다."""
    url = "https://trends.google.com/trending/rss?geo=KR"
    with httpx.Client(timeout=6.0, follow_redirects=True) as client:
        resp = client.get(url, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        root = ET.fromstring(resp.text)

    ns = {"ht": "https://trends.google.com/trending/rss"}
    items: list[dict[str, Any]] = []
    for item in root.findall(".//item")[:20]:
        title = (item.findtext("title") or "").strip()
        traffic = (item.findtext("ht:approx_traffic", namespaces=ns) or "").strip()
        news_title = (item.findtext("ht:news_item/ht:news_item_title", namespaces=ns) or "").strip()
        news_url = (item.findtext("ht:news_item/ht:news_item_url", namespaces=ns) or "").strip() or None
        if not title:
            continue
        combined = f"{title} {news_title}".lower()
        # 카테고리 무관한 전역 검색어(정치·스포츠·연예 등) 유입 차단
        if match_tokens and not any(tok in combined for tok in match_tokens):
            continue
        display_title = f"[급상승 검색어] {title}" + (f" — {news_title}" if news_title else "")
        items.append(
            {
                "source_type": "google_trends",
                "title": display_title[:140],
                "url": news_url,
                "metric": f"Google Trends {traffic}" if traffic else "Google Trends KR",
            }
        )
        if len(items) >= limit:
            break
    return items


def _fetch_youtube_signal_titles(
    category: str,
    user_topic: Optional[str],
    limit: int = 10,
) -> list[dict[str, Any]]:
    """최근 30일 이내 업로드된 카테고리 특화 YouTube 영상을 수집합니다."""
    try:
        profile = _resolve_category_profile(category, user_topic)
        published_after = (
            datetime.now(timezone.utc) - timedelta(days=30)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

        if user_topic and user_topic.strip():
            # user_topic(중분류 포함)에 성별·카테고리 맥락을 자연스럽게 보존해 검색 정확도를 높임
            topic_clean = build_clean_youtube_query("", user_topic, max_tokens=3) or user_topic.strip()
            cat_clean = (category or "").strip()
            cat_lower = cat_clean.lower()
            if any(tok in cat_lower for tok in ("남성", "남자")) and not any(
                tok in topic_clean for tok in ("남자", "남성", "남친", "옴므", "맨즈")
            ):
                topic_clean = f"남자 {topic_clean}".strip()
            elif any(tok in cat_lower for tok in ("여성", "여자")) and not any(
                tok in topic_clean for tok in ("여자", "여성", "여친")
            ):
                topic_clean = f"여자 {topic_clean}".strip()
            elif "/" not in cat_clean and len(topic_clean.split()) <= 2:
                base_cat = cat_clean.replace("리뷰", "").strip()
                if base_cat and base_cat.lower() not in topic_clean.lower():
                    topic_clean = f"{topic_clean} {base_cat}".strip()
            queries = [topic_clean]
        else:
            queries = [q for q in (profile.get("yt_queries") or []) if q][:2]
            if not queries:
                queries = [build_clean_youtube_query(category, None, max_tokens=3) or category.strip()]

        per_query_limit = max(8, limit // len(queries) + 3)

        def _run_one(q: str) -> list[dict[str, Any]]:
            try:
                vids = search_trending_videos(
                    category=category,
                    user_topic=user_topic,
                    max_results=per_query_limit,
                    raw_query=q,
                    published_after=published_after,
                    order="relevance",
                )
                vids.sort(key=lambda v: int(v.get("view_count") or 0), reverse=True)
                return vids
            except YouTubeAPIError:
                return []

        if len(queries) == 1:
            buckets = [_run_one(queries[0])]
        else:
            with ThreadPoolExecutor(max_workers=len(queries)) as sub_pool:
                buckets = list(sub_pool.map(_run_one, queries))

        # 여러 도메인 쿼리 결과를 균형 있게 교차 병합(예: 먹방 + 신상 맛집, 또는 요리 + 먹방)
        videos: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        max_len = max((len(b) for b in buckets), default=0)
        for idx in range(max_len):
            for b in buckets:
                if idx >= len(b):
                    continue
                v = b[idx]
                vid = v.get("video_id") or v.get("url")
                if vid and vid in seen_ids:
                    continue
                if vid:
                    seen_ids.add(vid)
                videos.append(v)
        items: list[dict[str, Any]] = []
        for v in videos[:limit]:
            views_str = _format_views_kr(v.get("view_count"))
            ago_str = _format_published_ago(v.get("published_at"))
            metric = " · ".join(p for p in [views_str, ago_str] if p) or "YouTube 최근 30일"
            items.append(
                {
                    "source_type": "youtube_recent",
                    "title": f"{v.get('title', '')} ({v.get('channel_name', '')})",
                    "url": v.get("url"),
                    "metric": metric,
                }
            )
        return items
    except YouTubeAPIError:
        return []


def _fetch_youtube_kr_popular(
    video_category_id: Optional[str],
    limit: int = 8,
) -> list[dict[str, Any]]:
    """해당 카테고리 videoCategoryId가 있을 때만 한국 YouTube 인기 차트를 조회합니다 (타 분야 잡음 차단)."""
    if not video_category_id:
        return []
    try:
        videos = fetch_kr_most_popular_videos(
            max_results=limit,
            video_category_id=video_category_id,
        )
        items: list[dict[str, Any]] = []
        for v in videos[:limit]:
            views_str = _format_views_kr(v.get("view_count"))
            ago_str = _format_published_ago(v.get("published_at"))
            metric = " · ".join(p for p in ["KR 카테고리 인기", views_str, ago_str] if p)
            items.append(
                {
                    "source_type": "youtube_popular",
                    "title": f"{v.get('title', '')} ({v.get('channel_name', '')})",
                    "url": v.get("url"),
                    "metric": metric,
                }
            )
        return items
    except YouTubeAPIError:
        return []


@tool
def fetch_total_trend_signals_tool(
    category: str,
    user_topic: Optional[str] = None,
) -> dict[str, Any]:
    """입력 카테고리에 정밀 필터링된 최근 30일 YouTube·카테고리 인기 차트·최근 14일 뉴스·구글 트렌드를 수집합니다."""
    try:
        profile = _resolve_category_profile(category, user_topic)
        news_query = (
            f"{profile['news_query']} {user_topic}".strip()
            if (user_topic and user_topic.strip())
            else profile["news_query"]
        )
        match_tokens = list(profile.get("match_tokens") or [])
        if user_topic and user_topic.strip():
            match_tokens.extend(t.lower() for t in user_topic.split() if len(t) >= 2)

        with ThreadPoolExecutor(max_workers=4) as pool:
            f_yt_recent = pool.submit(_fetch_youtube_signal_titles, category, user_topic, 10)
            f_yt_popular = pool.submit(_fetch_youtube_kr_popular, profile.get("yt_category_id"), 8)
            f_news = pool.submit(_fetch_google_news_headlines, news_query, 8)
            f_trends = pool.submit(_fetch_google_trends_kr, match_tokens, 6)

            def _safe(fut) -> list[dict[str, Any]]:
                try:
                    return fut.result()
                except Exception:
                    return []

            yt_recent = _safe(f_yt_recent)
            yt_popular = _safe(f_yt_popular)
            news_items = _safe(f_news)
            google_trends = _safe(f_trends)

        # 중복 URL 제거
        seen_urls: set[str] = set()
        all_items: list[dict[str, Any]] = []
        for item in yt_recent + yt_popular + news_items + google_trends:
            url = item.get("url")
            if url and url in seen_urls:
                continue
            if url:
                seen_urls.add(url)
            all_items.append(item)

        indexed_signals = [{"signal_id": f"S{idx}", **item} for idx, item in enumerate(all_items, start=1)]

        if not indexed_signals:
            return {
                "ok": False,
                "error": "외부 실시간 트렌드 신호를 수집하지 못했습니다.",
                "hint": "카테고리 도메인 지식 또는 Mock 트렌드 목록으로 fallback 하세요.",
            }

        return {
            "ok": True,
            "query": news_query,
            "counts": {
                "youtube_recent_30d": len(yt_recent),
                "youtube_kr_popular": len(yt_popular),
                "google_news_14d": len(news_items),
                "google_trends_kr": len(google_trends),
            },
            "signals": indexed_signals,
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": f"트렌드 신호 수집 중 오류: {exc}",
            "hint": "수집 가능한 범위 또는 fallback 데이터로 트렌드를 요약하세요.",
        }
