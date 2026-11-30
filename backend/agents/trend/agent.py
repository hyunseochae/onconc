"""1~3번 YouTube Trend Agent: 2-트랙 후보 수집 + 품질 컷 + 구독자 대비 떡상 지수 + LLM 관련도/퀄리티 랭킹.

[팀원 커스터마이징 가이드]
- 기존 디렉토리(backend/agents/trend/)를 유지하면서 YouTube Trend Agent 역할을 담당합니다.
- 검색 전략 변경, LangGraph create_react_agent 툴콜링 고도화, 자체 랭킹 점수 로직 추가 등을
  이 파일에서 자유롭게 구현하세요.
- 단, run_youtube_trend_agent() / run_trend_agent()가 RecommendResponse를 반환하는 계약만 유지하면
  전체 웹 앱과 그대로 호환됩니다.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import math
from typing import Any, Optional

from pydantic import BaseModel, Field

from backend.agents.total_trend.agent import validate_content_input
from backend.agents.trend.prompts import TREND_SYSTEM_PROMPT, TREND_USER_PROMPT_TEMPLATE
from backend.graph.config import config
from backend.schemas.discovery import RecommendResponse, VideoCandidate
from backend.services.youtube_api import (
    batch_check_youtube_shorts,
    build_clean_youtube_query,
    fetch_channel_metadata,
)
from backend.tools.discovery_tools import (
    get_creator_videos_tool,
    search_trending_videos_tool,
)


class _VideoRelevanceItem(BaseModel):
    video_id: str
    relevance_score: int = Field(default=0, ge=0, le=100)
    content_quality_score: int = Field(default=60, ge=0, le=100)
    originality_score: int = Field(default=70, ge=0, le=100)
    is_original_creator: bool = True
    is_relevant: bool = False
    reason: str = ""
    trend_keywords: list[str] = Field(default_factory=list)


class _VideoRelevanceBatch(BaseModel):
    items: list[_VideoRelevanceItem] = Field(default_factory=list)


def _build_mock_candidates(
    category: str,
    benchmark_creator: Optional[str],
    user_topic: Optional[str],
    max_results: int,
) -> list[VideoCandidate]:
    """YOUTUBE_API_KEY가 아예 설정되지 않은 개발 환경 전용 샘플 추천 목록."""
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
            like_count=18400,
            comment_count=620,
            channel_subscriber_count=95000,
            outlier_ratio=5.07,
            like_rate=3.82,
            quality_score=91,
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
            like_count=12100,
            comment_count=430,
            channel_subscriber_count=110000,
            outlier_ratio=2.9,
            like_rate=3.79,
            quality_score=87,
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
            like_count=9400,
            comment_count=310,
            channel_subscriber_count=62000,
            outlier_ratio=3.63,
            like_rate=4.18,
            quality_score=85,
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
            like_count=7200,
            comment_count=245,
            channel_subscriber_count=84000,
            outlier_ratio=2.12,
            like_rate=4.04,
            quality_score=83,
            duration_seconds=510,
            reason="근거 자료 화면 인서트와 빠른 B-roll 전환이 돋보여 정보성 채널 벤치마킹 레퍼런스로 적합합니다.",
            trend_keywords=[category, "데이터검증", "정보형"],
        ),
    ]
    return samples[: max(1, min(max_results, len(samples)))]


def _days_since(published_at: Optional[str]) -> int:
    if not published_at:
        return 180
    try:
        dt = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
        return max(1, (datetime.now(timezone.utc) - dt).days)
    except Exception:
        return 180


_REUPLOAD_TTS_CUES = (
    "출처:", "출처 :", "영상 출처", "원본 출처", "원본 영상",
    "credit:", "credits:", "cr:", "via tiktok", "via douyin",
    "틱톡", "tiktok", "도인", "douyin", "레딧", "reddit",
    "해외반응", "해외 반응", "외국반응", "외국 반응", "국뽕",
    "퍼온", "불펌", "타입캐스트", "typecast", "클로바더빙", "clova dubbing",
    "브류", "vrew", "ai 보이스", "ai보이스", "ai 더빙", "ai더빙", "tts",
)
_AFFILIATE_FARM_CUES = (
    "쿠팡 파트너스", "쿠팡파트너스", "이 포스팅은 쿠팡",
    "수수료를 제공받", "수수료를 지급받",
    "고정댓글 링크", "고정 댓글 링크", "구매 링크는 고정",
    "프로필 링크에서 구매", "프로필 링크 확인", "링크는 프로필",
)
_CLICKBAIT_AGGREGATOR_CUES = (
    "충격", "ㄷㄷ", "실화", "경악", "소름",
    "알고계셨나요", "알고 계셨나요", "모르면 손해", "안 보면 손해",
    "99%가 모르는", "전 세계가", "외국인들이", "1분 요약", "1분 정리",
    "레전드 반응", "역대급 반응",
)
_AGGREGATOR_CHANNEL_CUES = (
    "모음", "랭킹", "이슈", "꿀팁", "정보통", "1분",
    "쇼츠", "shorts", "클립", "clip", "알려드림",
    "궁금", "팩트", "썰", "스토리", "지식", "상식", "리뷰왕", "추천템",
)


def _assess_clipfarm_risk(
    video: dict[str, Any],
    subs: Optional[int],
    video_count: Optional[int],
    like_rate: Optional[float],
) -> tuple[float, list[str]]:
    """남의 영상 짜깁기·AI TTS 양산형·쿠팡 어필리에이트 팜·공장형 채널 신호를 점수화합니다."""
    title = str(video.get("title") or "")
    desc = str(video.get("description") or "")
    channel = str(video.get("channel_name") or "")
    duration = video.get("duration_seconds")
    views = int(video.get("view_count") or 0)
    comments = video.get("comment_count")

    title_lower = title.lower()
    blob_lower = f"{title} {desc} {channel}".lower()
    channel_lower = channel.lower()

    penalty = 0.0
    flags: list[str] = []

    reupload_hits = [cue for cue in _REUPLOAD_TTS_CUES if cue in blob_lower]
    if reupload_hits:
        penalty += min(45.0, 28.0 + (len(reupload_hits) - 1) * 10.0)
        flags.append(f"재업로드/TTS신호({','.join(reupload_hits[:2])})")

    affiliate_hits = [cue for cue in _AFFILIATE_FARM_CUES if cue in blob_lower]
    is_short_video = duration is not None and int(duration) <= 185
    is_small_channel = subs is None or subs < 20_000
    if affiliate_hits and (is_short_video or is_small_channel):
        penalty += 28.0
        flags.append(f"어필리에이트팜({affiliate_hits[0]})")

    clickbait_hits = [cue for cue in _CLICKBAIT_AGGREGATOR_CUES if cue in title_lower]
    if len(clickbait_hits) >= 2:
        penalty += 18.0
        flags.append(f"어그로제목({','.join(clickbait_hits[:2])})")
    elif len(clickbait_hits) == 1:
        penalty += 8.0
        flags.append(f"어그로표현({clickbait_hits[0]})")

    agg_channel_hit = next((cue for cue in _AGGREGATOR_CHANNEL_CUES if cue in channel_lower), None)
    if agg_channel_hit and ((subs is None or subs < 30_000) or reupload_hits or clickbait_hits):
        penalty += 14.0
        flags.append(f"모음/양산채널명({agg_channel_hit})")

    if video_count is not None and subs is not None:
        if video_count >= 150 and subs < 10_000:
            penalty += 18.0
            flags.append(f"공장형업로드(영상{video_count}개/구독{subs})")
        elif video_count >= 400 and subs < 30_000:
            penalty += 15.0
            flags.append(f"대량양산채널(영상{video_count}개/구독{subs})")

    if views >= 50_000 and comments is not None and int(comments) > 0:
        comment_ratio = int(comments) / float(views)
        if comment_ratio < 0.0001:
            penalty += 12.0
            flags.append("조회수대비초저댓글")

    if like_rate is not None and views >= 10_000 and like_rate < 0.4:
        penalty += 15.0
        flags.append("초저좋아요율")

    return round(min(70.0, penalty), 1), flags


def _filter_clipfarm_candidates(
    videos: list[dict[str, Any]],
    max_results: int,
    mode: str,
) -> list[dict[str, Any]]:
    """trending 모드에서 명백한 클립 짜깁기·TTS·어필리에이트 스팸(penalty >= 28)을 LLM 전달 전에 1차 배제합니다."""
    if not videos or mode == "creator":
        return videos

    clean = [v for v in videos if float(v.get("clipfarm_penalty", 0.0)) < 28.0]
    min_clean = max(max_results, 4)
    if len(clean) >= min_clean:
        return clean

    if clean:
        # 클린 후보가 일부라도 있으면 상위에 배치하고, 부족분만 위험도가 낮은 순으로 보충
        seen = {v["video_id"] for v in clean}
        rest = sorted(
            [v for v in videos if v["video_id"] not in seen],
            key=lambda x: (float(x.get("clipfarm_penalty", 0.0)), -float(x.get("quant_quality_score", 0.0))),
        )
        return clean + rest[: max(max_results * 2, 8) - len(clean)]

    return videos


def _enrich_quality_metrics(videos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """채널 메타데이터(구독자 수·총 영상 수)를 1회 일괄 조회해 떡상 지수, 좋아요율, 클립팜 리스크, 정량 품질 점수를 계산합니다."""
    if not videos:
        return []

    channel_ids = [str(v.get("channel_id") or "") for v in videos if v.get("channel_id")]
    meta_map = fetch_channel_metadata(channel_ids) if (channel_ids and config.has_youtube_key) else {}

    enriched: list[dict[str, Any]] = []
    for v in videos:
        item = dict(v)
        views = int(item.get("view_count") or 0)
        likes = item.get("like_count")
        comments = item.get("comment_count")
        cid = item.get("channel_id")
        ch_meta = meta_map.get(cid, {}) if cid else {}
        subs = ch_meta.get("subscriber_count")
        video_count = ch_meta.get("video_count")

        like_rate: Optional[float] = None
        if likes is not None and views > 0:
            like_rate = round((int(likes) / float(views)) * 100.0, 2)

        outlier_ratio: Optional[float] = None
        if subs is not None and subs >= 500 and views > 0:
            outlier_ratio = round(views / float(subs), 2)

        days = _days_since(item.get("published_at"))
        views_per_day = views / float(days)

        # 정량 품질 점수 (0~100): 조회수 규모 + 구독자 규모 보정 떡상 지수 + 참여도 + 속도 + 크리에이터 신뢰도 - 스팸/클립팜 감점
        view_score = min(32.0, max(0.0, (math.log10(max(views, 1)) - 2.0) * 8.0))

        # 소규모 TTS 클립팜 채널(구독 5천 미만)의 outlier_ratio 착시를 방지하기 위해 구독자 구간별 상한 차등 적용
        if outlier_ratio is not None:
            if subs is not None and subs < 5_000:
                outlier_cap = 10.0
            elif subs is not None and subs < 15_000:
                outlier_cap = 18.0
            else:
                outlier_cap = 25.0
            outlier_score = min(outlier_cap, math.log1p(outlier_ratio) * 10.0)
        else:
            outlier_score = 7.0

        engage_score = (
            min(20.0, like_rate * 4.5)
            if like_rate is not None
            else 6.0
        )
        velocity_score = min(16.0, max(0.0, math.log10(max(views_per_day, 1.0)) * 3.8))

        # 오리지널 크리에이터 신뢰도 보너스 (안정적 구독자 기반 + 활발한 댓글 소통)
        creator_bonus = 0.0
        if subs is not None and subs >= 50_000:
            creator_bonus += 7.0
        elif subs is not None and subs >= 10_000:
            creator_bonus += 4.0
        if views >= 1_000 and comments is not None and (int(comments) / float(views)) >= 0.0005:
            creator_bonus += 5.0

        clipfarm_penalty, clipfarm_flags = _assess_clipfarm_risk(
            video=item,
            subs=subs,
            video_count=video_count,
            like_rate=like_rate,
        )

        penalty = clipfarm_penalty
        title = str(item.get("title") or "")
        if title.count("#") >= 5:
            penalty += 10.0
        if comments is not None and int(comments) == 0:
            penalty += 8.0

        quant_score = max(
            0.0,
            min(100.0, view_score + outlier_score + engage_score + velocity_score + creator_bonus - penalty),
        )

        item["channel_subscriber_count"] = subs
        item["channel_video_count"] = video_count
        item["outlier_ratio"] = outlier_ratio
        item["like_rate"] = like_rate
        item["views_per_day"] = round(views_per_day, 1)
        item["clipfarm_penalty"] = clipfarm_penalty
        item["clipfarm_flags"] = clipfarm_flags
        item["quant_quality_score"] = round(quant_score, 1)
        enriched.append(item)

    enriched.sort(key=lambda x: x["quant_quality_score"], reverse=True)
    return enriched


_MALE_TARGET_CUES = ("남성", "남자", "남친", "옴므", "맨즈", "그루밍", "남대생", "남고생", "아재", "오빠", "형")
_FEMALE_TARGET_CUES = ("여성", "여자", "여친", "언니", "원피스", "스커트", "치마", "블라우스", "핸드백", "미니백", "네일", "속눈썹", "브라", "임부복", "워킹맘", "레깅스")
_FEMALE_STRICT_EXCLUDE = ("여성", "여자", "언니", "여친룩", "원피스", "스커트", "치마", "블라우스", "핸드백", "미니백", "네일", "속눈썹", "브라", "임부복", "워킹맘", "오피스룩", "하객룩")
_MALE_STRICT_EXCLUDE = ("남성", "남자", "남친룩", "옴므", "맨즈", "그루밍", "면도", "포마드", "수염", "아재", "남대생", "남고생")


def _extract_target_gender(category: str, user_topic: Optional[str] = None) -> Optional[str]:
    """카테고리/주제에서 명시적 타겟 성별('male' | 'female' | None)을 추출합니다."""
    cat = (category or "").strip()
    topic = (user_topic or "").strip()
    has_male = any(tok in cat for tok in ("남성", "남자"))
    has_female = any(tok in cat for tok in ("여성", "여자"))
    if has_male and not has_female:
        return "male"
    if has_female and not has_male:
        return "female"
    topic_male = any(tok in topic for tok in ("남성", "남자", "남친룩", "옴므", "맨즈"))
    topic_female = any(tok in topic for tok in ("여성", "여자", "여친룩", "원피스", "스커트"))
    if topic_male and not topic_female:
        return "male"
    if topic_female and not topic_male:
        return "female"
    return None


def _enforce_gender_query(query: str, target_gender: Optional[str]) -> str:
    """타겟 성별이 지정된 경우 YouTube 검색어에 '남자'/'여자'를 강제 포함해 반대 성별 유입을 차단합니다."""
    cleaned = (query or "").strip()
    if not cleaned or not target_gender:
        return cleaned
    if target_gender == "male" and not any(tok in cleaned for tok in ("남자", "남성", "남친", "옴므", "맨즈")):
        return f"남자 {cleaned}"
    if target_gender == "female" and not any(tok in cleaned for tok in ("여자", "여성", "여친")):
        return f"여자 {cleaned}"
    return cleaned


def _filter_by_target_gender(
    videos: list[dict[str, Any]],
    target_gender: Optional[str],
) -> list[dict[str, Any]]:
    """타겟 성별이 지정된 경우 반대 성별 키워드 영상을 1차 제외하고 타겟 성별 명시 영상에 가산점을 줍니다."""
    if not videos or not target_gender:
        return videos

    filtered: list[dict[str, Any]] = []
    for v in videos:
        blob = f"{v.get('title', '')} {v.get('channel_name', '')} {v.get('description', '')}"
        if target_gender == "male":
            if any(tok in blob for tok in _FEMALE_STRICT_EXCLUDE) and not any(
                tok in blob for tok in ("남자", "남성", "남녀공용", "유니섹스")
            ):
                continue
            item = dict(v)
            score = float(item.get("quant_quality_score", 50.0))
            if any(tok in blob for tok in _MALE_TARGET_CUES):
                score = min(100.0, score + 14.0)
            item["quant_quality_score"] = round(score, 1)
            filtered.append(item)
        elif target_gender == "female":
            if any(tok in blob for tok in _MALE_STRICT_EXCLUDE) and not any(
                tok in blob for tok in ("여자", "여성", "남녀공용", "유니섹스")
            ):
                continue
            item = dict(v)
            score = float(item.get("quant_quality_score", 50.0))
            if any(tok in blob for tok in _FEMALE_TARGET_CUES):
                score = min(100.0, score + 14.0)
            item["quant_quality_score"] = round(score, 1)
            filtered.append(item)

    if not filtered:
        return videos
    filtered.sort(key=lambda x: float(x.get("quant_quality_score", 0.0)), reverse=True)
    return filtered


def _apply_quality_floor(
    videos: list[dict[str, Any]],
    max_results: int,
) -> list[dict[str, Any]]:
    """단계적 최소 조회수·참여도 컷을 적용해 저퀄 양산형 영상을 걸러냅니다."""
    if not videos:
        return []

    # 1) 가능한 경우 댓글 활성 + 좋아요율 정상 + 최소 조회수 컷을 단계적으로 완화하며 충분한 풀 확보
    min_pool = max(max_results * 2, 8)
    for min_views, min_like_rate, require_comments in [
        (10000, 0.5, True),
        (3000, 0.4, True),
        (1000, 0.0, False),
    ]:
        passed = [
            v for v in videos
            if int(v.get("view_count") or 0) >= min_views
            and (v.get("like_rate") is None or float(v["like_rate"]) >= min_like_rate)
            and (not require_comments or v.get("comment_count") is None or int(v["comment_count"]) > 0)
        ]
        if len(passed) >= min_pool:
            return passed
        if len(passed) >= max_results:
            # 부족한 만큼 차순위 고품질 후보 보충
            seen = {v["video_id"] for v in passed}
            extras = [v for v in videos if v["video_id"] not in seen][: min_pool - len(passed)]
            return passed + extras

    return videos


def _select_diverse_by_channel(
    items: list[Any],
    max_results: int,
    get_channel_key: Any,
    allow_duplicates: bool = False,
) -> list[Any]:
    """trending 모드에서 한 채널 영상이 중복 도배되지 않도록 채널당 1개 우선(부족 시 최대 2개)으로 선별합니다."""
    if allow_duplicates or len(items) <= 1:
        return items[:max_results]

    selected: list[Any] = []
    counts: dict[str, int] = {}
    overflow: list[Any] = []

    for item in items:
        key = str(get_channel_key(item) or "").strip().lower()
        if key and counts.get(key, 0) >= 1:
            overflow.append(item)
            continue
        selected.append(item)
        if key:
            counts[key] = counts.get(key, 0) + 1
        if len(selected) >= max_results:
            return selected

    # 고유 채널이 부족할 때만 채널당 최대 2개까지 보충
    for item in overflow:
        key = str(get_channel_key(item) or "").strip().lower()
        if key and counts.get(key, 0) >= 2:
            continue
        selected.append(item)
        if key:
            counts[key] = counts.get(key, 0) + 1
        if len(selected) >= max_results:
            break

    return selected


def _to_candidate(
    v: dict[str, Any],
    reason: str,
    trend_keywords: list[str],
    quality_score: Optional[int] = None,
) -> VideoCandidate:
    return VideoCandidate(
        video_id=v["video_id"],
        url=v["url"],
        title=v["title"],
        channel_name=v["channel_name"],
        thumbnail_url=v.get("thumbnail_url"),
        published_at=v.get("published_at"),
        view_count=v.get("view_count"),
        like_count=v.get("like_count"),
        comment_count=v.get("comment_count"),
        channel_subscriber_count=v.get("channel_subscriber_count"),
        outlier_ratio=v.get("outlier_ratio"),
        like_rate=v.get("like_rate"),
        quality_score=quality_score if quality_score is not None else int(round(v.get("quant_quality_score", 70))),
        duration_seconds=v.get("duration_seconds"),
        reason=reason,
        trend_keywords=trend_keywords,
    )


def _rank_and_filter_with_llm(
    raw_videos: list[dict[str, Any]],
    category: str,
    benchmark_creator: Optional[str],
    user_topic: Optional[str],
    search_query: str,
    mode: str,
    max_results: int,
    evaluated_ids_out: Optional[set[str]] = None,
) -> Optional[list[VideoCandidate]]:
    """정량 품질 필터를 통과한 상위 12개 후보를 VLM/LLM으로 관련도·오리지널리티·완성도 평가 후 최종 랭킹합니다."""
    if not config.has_openai_key or not raw_videos:
        return None

    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI
        from backend.graph.config import build_chat_openai_kwargs

        llm = ChatOpenAI(
            **build_chat_openai_kwargs(
                config.llm_model,
                api_key=config.openai_api_key,
                temperature=0.1,
                max_tokens=2000,
            ),
            timeout=50,
            max_retries=1,
        ).with_structured_output(_VideoRelevanceBatch)

        # LLM에 넘길 후보도 한 채널이 도배되지 않도록 사전 다양화 (최대 1개/채널 우선)
        pre_diverse = (
            raw_videos[:14]
            if mode == "creator"
            else _select_diverse_by_channel(
                raw_videos,
                max_results=14,
                get_channel_key=lambda v: v.get("channel_id") or v.get("channel_name"),
                allow_duplicates=False,
            )
        )
        target_gender = _extract_target_gender(category, user_topic)
        # trending 모드(또는 성별 타겟 지정 시)에는 상위 12개 후보의 썸네일 이미지(detail="low")를 함께 넘겨
        # 오리지널 크리에이터 여부(남의 영상 TTS 짜깁기 배제) 및 타겟 성별을 멀티모달 시각 검증
        use_visual_verify = (mode == "trending") or (target_gender in {"male", "female"})
        eval_pool = pre_diverse[:12] if use_visual_verify else pre_diverse
        if evaluated_ids_out is not None:
            for v in eval_pool:
                if v.get("video_id"):
                    evaluated_ids_out.add(str(v["video_id"]))
        compact_videos = [
            {
                "video_id": v["video_id"],
                "title": v["title"],
                "channel_name": v["channel_name"],
                "view_count": v.get("view_count"),
                "subscriber_count": v.get("channel_subscriber_count"),
                "channel_video_count": v.get("channel_video_count"),
                "outlier_ratio": v.get("outlier_ratio"),
                "like_rate_pct": v.get("like_rate"),
                "comment_count": v.get("comment_count"),
                "published_at": (v.get("published_at") or "")[:10],
                "duration_seconds": v.get("duration_seconds"),
                "description": (v.get("description") or "")[:240],
                "clipfarm_flags": v.get("clipfarm_flags") or [],
            }
            for v in eval_pool
        ]

        effective_category_prompt = (
            category
            or (f"{benchmark_creator} 채널 대표 영상" if benchmark_creator else "전체")
        )
        user_prompt = TREND_USER_PROMPT_TEMPLATE.format(
            category=effective_category_prompt,
            benchmark_creator=benchmark_creator or "미지정 (카테고리·주제 탐색)",
            user_topic=user_topic or "미지정",
            search_query=search_query or (benchmark_creator or ""),
            mode=mode,
            max_results=max_results,
            raw_videos_json=json.dumps(compact_videos, ensure_ascii=False),
        )

        batch: Any = None
        if use_visual_verify:
            visual_rules = [
                "[썸네일 시각 검증 필수 지시 — 오리지널 크리에이터 판별]",
                "1. 아래 각 영상의 썸네일을 직접 보고 **크리에이터 본인이 촬영·출연·시연·제작한 오리지널 영상**인지 판별하세요.",
                "2. 해외 틱톡/도인/릴스/TV·뉴스/타인 영상을 짜깁기하고 상하단에 검은·노란·빨간 어그로 자막 바('충격', 'ㄷㄷ', '이유', '모르면 손해')를 덮어 TTS로 설명하는 양산형 쇼츠, 정지 이미지 슬라이드쇼, 쿠팡 링크 유도형 스팸 영상은 반드시 `is_original_creator: false`, `originality_score: 20 이하`, `content_quality_score: 25 이하`로 탈락시키세요.",
            ]
            if target_gender in {"male", "female"}:
                gender_ko = "남성(남자 출연자·남성복/남성용)" if target_gender == "male" else "여성(여자 출연자·여성복/여성용)"
                opp_ko = "여성(여자 출연자·여성복)" if target_gender == "male" else "남성(남자 출연자·남성복)"
                visual_rules.append(
                    f"3. [타겟 성별 엄수] 사용자는 **{gender_ko}** 콘텐츠를 원합니다. "
                    f"제목에 성별 표기가 없더라도 썸네일 속 출연자/착용 모델이 {opp_ko}이면 "
                    f"반드시 `is_relevant: false`, `relevance_score: 15`로 제외하세요."
                )

            mm_blocks: list[dict[str, Any]] = [
                {
                    "type": "text",
                    "text": f"{user_prompt}\n\n" + "\n".join(visual_rules),
                }
            ]
            for v in eval_pool:
                thumb = v.get("thumbnail_url") or f"https://i.ytimg.com/vi/{v['video_id']}/hqdefault.jpg"
                mm_blocks.append({"type": "text", "text": f"video_id={v['video_id']} | 제목={v['title']} | 채널={v['channel_name']}"})
                mm_blocks.append({"type": "image_url", "image_url": {"url": thumb, "detail": "low"}})
            try:
                vlm_ranker = ChatOpenAI(
                    **build_chat_openai_kwargs(
                        config.vlm_model,
                        api_key=config.openai_api_key,
                        temperature=0.1,
                        max_tokens=2000,
                    ),
                    timeout=50,
                    max_retries=1,
                ).with_structured_output(_VideoRelevanceBatch)
                batch = vlm_ranker.invoke(
                    [
                        SystemMessage(content=TREND_SYSTEM_PROMPT),
                        HumanMessage(content=mm_blocks),
                    ]
                )
            except Exception:
                batch = None

        if not isinstance(batch, _VideoRelevanceBatch):
            try:
                batch = llm.invoke(
                    [
                        SystemMessage(content=TREND_SYSTEM_PROMPT),
                        HumanMessage(content=user_prompt),
                    ]
                )
            except Exception:
                # 상위 추론 모델 지연/실패 시 빠른 모델로 1회 재시도
                fallback_llm = ChatOpenAI(
                    **build_chat_openai_kwargs(
                        "gpt-5.4-mini",
                        api_key=config.openai_api_key,
                        temperature=0.1,
                        max_tokens=1500,
                    ),
                    timeout=35,
                    max_retries=1,
                ).with_structured_output(_VideoRelevanceBatch)
                batch = fallback_llm.invoke(
                    [
                        SystemMessage(content=TREND_SYSTEM_PROMPT),
                        HumanMessage(content=user_prompt),
                    ]
                )
        if not isinstance(batch, _VideoRelevanceBatch):
            return None

        raw_map = {v["video_id"]: v for v in raw_videos}
        scored: list[tuple[float, dict[str, Any], _VideoRelevanceItem]] = []
        for item in batch.items:
            raw_v = raw_map.get(item.video_id)
            if not raw_v:
                continue
            if not item.is_relevant or item.relevance_score < 55:
                continue
            if mode == "trending" and (not item.is_original_creator or item.originality_score < 55):
                continue

            quant = float(raw_v.get("quant_quality_score", 50.0))
            # 최종 퀄리티 점수: 관련도(30%) + 콘텐츠 완성도(20%) + 오리지널리티(20%) + 정량 품질(30%)
            final_score = (
                item.relevance_score * 0.30
                + item.content_quality_score * 0.20
                + item.originality_score * 0.20
                + quant * 0.30
            )
            scored.append((final_score, raw_v, item))

        scored.sort(key=lambda x: x[0], reverse=True)
        diverse_scored = _select_diverse_by_channel(
            scored,
            max_results=max_results,
            get_channel_key=lambda entry: entry[1].get("channel_id") or entry[1].get("channel_name"),
            allow_duplicates=(mode == "creator"),
        )
        selected: list[VideoCandidate] = []
        for final_score, raw_v, item in diverse_scored:
            selected.append(
                _to_candidate(
                    raw_v,
                    reason=(
                        item.reason
                        or f"'{user_topic or category}' 주제와 관련도가 높고 시청자 반응이 검증된 영상입니다."
                    ),
                    trend_keywords=item.trend_keywords or [kw for kw in [category, user_topic] if kw],
                    quality_score=max(1, min(100, int(round(final_score)))),
                )
            )
        return selected
    except Exception:
        return None


def _filter_videos_by_format(
    videos: list[dict[str, Any]],
    video_format: str,
) -> list[dict[str, Any]]:
    """세로형 숏츠(최대 3분=180초, /shorts/ 200 OK)와 가로형 롱폼(/shorts/ 303 또는 3분 초과)을 정확히 구분합니다."""
    if video_format == "shorts":
        candidates = [
            v for v in videos
            if v.get("duration_seconds") is not None and 5 <= int(v["duration_seconds"]) <= 185
        ]
        if not candidates:
            return []
        shorts_flags = batch_check_youtube_shorts([v["video_id"] for v in candidates])
        verified_shorts: list[dict[str, Any]] = []
        for v in candidates:
            flag = shorts_flags.get(v["video_id"])
            if flag is True:
                verified_shorts.append(v)
            elif flag is None:
                title_lower = str(v.get("title", "")).lower()
                if "#short" in title_lower or int(v["duration_seconds"]) <= 60:
                    verified_shorts.append(v)
        return verified_shorts

    if video_format == "longform":
        short_range_ids = [
            v["video_id"]
            for v in videos
            if v.get("duration_seconds") is not None and int(v["duration_seconds"]) <= 185
        ]
        shorts_flags = batch_check_youtube_shorts(short_range_ids) if short_range_ids else {}
        longform_videos: list[dict[str, Any]] = []
        for v in videos:
            dur = v.get("duration_seconds")
            if dur is None or int(dur) > 3600:
                continue
            if int(dur) > 185:
                longform_videos.append(v)
            elif shorts_flags.get(v["video_id"]) is False and int(dur) >= 60:
                longform_videos.append(v)
        return longform_videos

    return videos


def _dedup_videos(video_lists: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    merged: list[dict[str, Any]] = []
    for vlist in video_lists:
        for v in vlist:
            vid = v.get("video_id")
            if vid and vid not in seen:
                seen.add(vid)
                merged.append(v)
    return merged


def _search_candidates(
    mode: str,
    category: str,
    benchmark_creator: Optional[str],
    user_topic: Optional[str],
    query: str,
    pool_size: int,
    video_format: str = "all",
) -> tuple[bool, list[dict[str, Any]]]:
    """2-트랙 병렬 검색(관련도순 + 최근 180일 인기순)으로 고퀄 후보 풀(25~35개)을 확보합니다."""
    yt_duration = (
        "short" if video_format == "shorts"
        else ("medium" if video_format == "longform" else None)
    )
    effective_query = (
        f"{query} shorts".strip()
        if (video_format == "shorts" and "short" not in query.lower() and "쇼츠" not in query)
        else query
    )

    if mode == "creator" and benchmark_creator:
        tool_result = get_creator_videos_tool.invoke(
            {
                "creator_name": benchmark_creator.strip(),
                "category": (user_topic or category or None),
                "max_results": pool_size,
                "video_duration": yt_duration,
            }
        )
        ok = bool(tool_result.get("ok"))
        raw = tool_result.get("videos", []) if ok else []
        filtered = _filter_videos_by_format(raw, video_format)
        return ok, filtered

    # trending 모드: 트랙 A(relevance) + 트랙 B(최근 180일 viewCount) 병렬 수집
    published_after_180d = (
        datetime.now(timezone.utc) - timedelta(days=180)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_rel = pool.submit(
            search_trending_videos_tool.invoke,
            {
                "category": category,
                "user_topic": user_topic,
                "max_results": pool_size,
                "raw_query": effective_query,
                "video_duration": yt_duration,
                "order": "relevance",
            },
        )
        f_pop = pool.submit(
            search_trending_videos_tool.invoke,
            {
                "category": category,
                "user_topic": user_topic,
                "max_results": pool_size,
                "raw_query": query,
                "video_duration": yt_duration,
                "published_after": published_after_180d,
                "order": "viewCount",
            },
        )
        res_rel = f_rel.result()
        res_pop = f_pop.result()

    ok = bool(res_rel.get("ok") or res_pop.get("ok"))
    merged_raw = _dedup_videos(
        [
            res_rel.get("videos", []) if res_rel.get("ok") else [],
            res_pop.get("videos", []) if res_pop.get("ok") else [],
        ]
    )
    filtered = _filter_videos_by_format(merged_raw, video_format)

    # 롱폼에서 medium(4~20분) 외 20분+ 고퀄 영상이 필요하거나 후보가 적으면 보강
    if ok and len(filtered) < 4:
        extra_res = search_trending_videos_tool.invoke(
            {
                "category": category,
                "user_topic": user_topic,
                "max_results": pool_size,
                "raw_query": query,
                "video_duration": "short" if video_format == "shorts" else None,
                "order": "relevance",
            }
        )
        if extra_res.get("ok"):
            extra_filtered = _filter_videos_by_format(extra_res.get("videos", []), video_format)
            filtered = _dedup_videos([filtered, extra_filtered])

    return ok, filtered


def _build_creator_friendly_query(
    category: str,
    user_topic: Optional[str],
    target_gender: Optional[str],
) -> str:
    """클립 짜깁기·TTS 양산형 영상 비율을 줄이고 본인 촬영 크리에이터 영상을 끌어오는 보조 검색어를 생성합니다."""
    base = build_clean_youtube_query(category, user_topic, max_tokens=3)
    cat = (category or "").strip()
    if any(k in cat for k in ("요리", "레시피")):
        suffix = "레시피"
    elif "먹방" in cat:
        suffix = "먹방 브이로그"
    elif "뷰티" in cat:
        suffix = "추천템 리뷰"
    elif "패션" in cat:
        suffix = "코디 하울"
    elif any(k in cat for k in ("IT", "테크", "가전", "리뷰")):
        suffix = "솔직 리뷰"
    elif any(k in cat for k in ("게임", "e스포츠")):
        suffix = "플레이 리뷰"
    elif any(k in cat for k in ("여행", "일상", "브이로그")):
        suffix = "브이로그"
    else:
        suffix = "솔직 후기"

    if suffix.split()[0] in base:
        query = base
    else:
        query = f"{base} {suffix}".strip()
    return _enforce_gender_query(query, target_gender)


def _merge_unique_candidates(
    primary: list[VideoCandidate],
    secondary: list[VideoCandidate],
    max_results: int,
    allow_duplicates: bool = False,
) -> list[VideoCandidate]:
    """1차·2차 검색에서 통과한 오리지널 후보들을 video_id 및 채널 중복 없이 병합합니다."""
    seen_ids = {c.video_id for c in primary}
    combined = list(primary)
    for cand in secondary:
        if cand.video_id not in seen_ids:
            seen_ids.add(cand.video_id)
            combined.append(cand)
    return _select_diverse_by_channel(
        combined,
        max_results=max_results,
        get_channel_key=lambda c: c.channel_name,
        allow_duplicates=allow_duplicates,
    )


def run_trend_agent(
    category: str,
    benchmark_creator: Optional[str] = None,
    user_topic: Optional[str] = None,
    max_results: int = 5,
    search_query: Optional[str] = None,
    video_format: str = "all",
) -> RecommendResponse:
    """1~2단계 YouTube Trend Agent 실행 진입점 (2-트랙 수집 + 오리지널 필터 + 떡상 지수 + VLM/LLM 랭킹)."""
    mode = "creator" if (benchmark_creator and benchmark_creator.strip()) else "trending"
    normalized_format = video_format if video_format in {"shorts", "longform", "all"} else "all"

    # 1) 입력 가드레일: 무의미한 입력(자모 나열 등) 즉시 차단
    #    크리에이터 또는 주제가 지정된 경우 카테고리는 선택 사항으로 허용
    clean_category = (category or "").strip()
    require_category = (mode != "creator") and not bool((user_topic or "").strip())
    invalid_msg = validate_content_input(
        clean_category,
        user_topic,
        benchmark_creator,
        require_category=require_category,
    )
    if invalid_msg:
        return RecommendResponse(
            category=clean_category,
            video_format=normalized_format,  # type: ignore[arg-type]
            benchmark_creator=benchmark_creator,
            user_topic=user_topic,
            mode=mode,
            is_mock=False,
            message=invalid_msg,
            videos=[],
        )

    # 2) 개발 환경(YouTube API 키 미설정)일 때만 Mock 반환
    if not config.has_youtube_key:
        mocks = _build_mock_candidates(clean_category or "크리에이터", benchmark_creator, user_topic, max_results)
        if normalized_format == "shorts":
            for m in mocks:
                m.duration_seconds = 42
        return RecommendResponse(
            category=clean_category,
            video_format=normalized_format,  # type: ignore[arg-type]
            benchmark_creator=benchmark_creator,
            user_topic=user_topic,
            mode=mode,
            is_mock=True,
            search_query_used=search_query or build_clean_youtube_query(clean_category, user_topic) or (benchmark_creator or "").strip(),
            videos=mocks,
        )

    # 3) 2-트랙 병렬 후보 수집 + 구독자/총영상수/클립팜감점 계산 + 타겟 성별 필터 + 1차 클립팜 배제 + 단계적 품질 컷
    category = clean_category
    target_gender = _extract_target_gender(category, user_topic)
    base_query = (search_query or "").strip() or build_clean_youtube_query(category, user_topic, max_tokens=4)
    primary_query = _enforce_gender_query(base_query, target_gender)
    pool_size = 16
    ok, raw_videos = _search_candidates(
        mode=mode,
        category=category,
        benchmark_creator=benchmark_creator,
        user_topic=user_topic,
        query=primary_query,
        pool_size=pool_size,
        video_format=normalized_format,
    )

    used_query = primary_query or (benchmark_creator or "").strip()
    candidates: list[VideoCandidate] = []
    evaluated_ids: set[str] = set()

    def _prepare_pool(videos_in: list[dict[str, Any]]) -> list[dict[str, Any]]:
        enriched = _enrich_quality_metrics(videos_in)
        gendered = _filter_by_target_gender(enriched, target_gender)
        original_pool = _filter_clipfarm_candidates(gendered, max_results=max_results, mode=mode)
        return _apply_quality_floor(original_pool, max_results=max_results)

    def _rank_pool(
        pool_in: list[dict[str, Any]],
        query_label: str,
        limit: int,
    ) -> list[VideoCandidate]:
        unseen_pool = [v for v in pool_in if str(v.get("video_id") or "") not in evaluated_ids]
        if not unseen_pool:
            return []

        filtered = _rank_and_filter_with_llm(
            raw_videos=unseen_pool,
            category=category,
            benchmark_creator=benchmark_creator,
            user_topic=user_topic,
            search_query=query_label,
            mode=mode,
            max_results=limit,
            evaluated_ids_out=evaluated_ids,
        )
        if filtered is not None:
            return filtered

        diverse_pool = _select_diverse_by_channel(
            unseen_pool,
            max_results=limit,
            get_channel_key=lambda v: v.get("channel_id") or v.get("channel_name"),
            allow_duplicates=(mode == "creator"),
        )
        for v in diverse_pool:
            if v.get("video_id"):
                evaluated_ids.add(str(v["video_id"]))
        return [
            _to_candidate(
                v,
                reason=(
                    f"'{benchmark_creator}' 채널의 관련 대표 영상입니다."
                    if mode == "creator"
                    else f"'{query_label}' 검색 결과 중 조회수·참여도가 우수한 영상입니다."
                ),
                trend_keywords=[kw for kw in [category, user_topic] if kw],
            )
            for v in diverse_pool
        ]

    if raw_videos:
        primary_pool = _prepare_pool(raw_videos)
        candidates = _rank_pool(primary_pool, used_query, limit=max_results)

        # 3-2) 1차 평가 풀(상위 12개)에서 필터 탈락으로 요청 개수(max_results)에 못 미치면
        #      같은 1차 검색 결과의 남은 차순위 후보를 추가 평가해 API 호출 없이 부족분을 보충
        if len(candidates) < max_results:
            extra_primary = _rank_pool(primary_pool, used_query, limit=max_results - len(candidates))
            if extra_primary:
                candidates = _merge_unique_candidates(
                    candidates,
                    extra_primary,
                    max_results=max_results,
                    allow_duplicates=(mode == "creator"),
                )

    # 4) 요청 개수(max_results)에 못 미치면 크리에이터 친화 쿼리('리뷰/하울/브이로그/레시피' 등)로 보강 검색 (trending 모드)
    creator_query_used: Optional[str] = None
    if len(candidates) < max_results and mode == "trending":
        creator_query = _build_creator_friendly_query(category, user_topic, target_gender)
        if creator_query and creator_query != primary_query:
            creator_query_used = creator_query
            ok_c, creator_videos = _search_candidates(
                mode=mode,
                category=category,
                benchmark_creator=None,
                user_topic=user_topic,
                query=creator_query,
                pool_size=pool_size,
                video_format=normalized_format,
            )
            ok = ok or ok_c
            if creator_videos:
                creator_pool = _prepare_pool(creator_videos)
                extra_candidates = _rank_pool(creator_pool, creator_query, limit=max_results - len(candidates))
                if extra_candidates:
                    was_empty = not candidates
                    candidates = _merge_unique_candidates(candidates, extra_candidates, max_results=max_results)
                    if was_empty:
                        used_query = creator_query

    # 5) 여전히 요청 개수(max_results)보다 적으면 핵심 2단어로 축약해 1회 자동 확장 보강 검색 (trending 모드)
    if len(candidates) < max_results and mode == "trending":
        relaxed_query = _enforce_gender_query(
            build_clean_youtube_query(category, user_topic, max_tokens=2),
            target_gender,
        )
        if relaxed_query and relaxed_query not in {primary_query, creator_query_used}:
            ok2, retry_videos = _search_candidates(
                mode=mode,
                category=category,
                benchmark_creator=None,
                user_topic=user_topic,
                query=relaxed_query,
                pool_size=pool_size,
                video_format=normalized_format,
            )
            ok = ok or ok2
            if retry_videos:
                retry_pool = _prepare_pool(retry_videos)
                relaxed_candidates = _rank_pool(retry_pool, relaxed_query, limit=max_results - len(candidates))
                if relaxed_candidates:
                    was_empty = not candidates
                    candidates = _merge_unique_candidates(candidates, relaxed_candidates, max_results=max_results)
                    if was_empty:
                        used_query = relaxed_query

    # 5) 일치 영상 없음 안내 (가짜 Mock 금지)
    if not candidates:
        format_label = "세로형 숏츠(최대 3분)" if normalized_format == "shorts" else ("가로형 롱폼" if normalized_format == "longform" else "유튜브")
        if mode == "creator" and benchmark_creator:
            msg = (
                f"'{benchmark_creator}' 채널에서 조건에 맞는 {format_label} 영상을 찾지 못했습니다. "
                "정확한 유튜브 채널명을 입력하거나 포맷/검색어를 바꿔보세요."
            )
        elif not ok:
            msg = "YouTube API 검색 중 일시적인 오류가 발생했습니다. 잠시 후 다시 시도해 주세요."
        else:
            msg = (
                f"'{user_topic or category}'(검색어: {used_query})에 맞는 {format_label} 영상을 찾지 못했습니다. "
                "주제를 2~3단어 핵심 키워드로 줄이거나 다른 포맷을 선택해 보세요."
            )
        return RecommendResponse(
            category=category,
            video_format=normalized_format,  # type: ignore[arg-type]
            benchmark_creator=benchmark_creator,
            user_topic=user_topic,
            mode=mode,
            is_mock=False,
            search_query_used=used_query,
            message=msg,
            videos=[],
        )

    return RecommendResponse(
        category=category,
        video_format=normalized_format,  # type: ignore[arg-type]
        benchmark_creator=benchmark_creator,
        user_topic=user_topic,
        mode=mode,
        is_mock=False,
        search_query_used=used_query,
        videos=candidates,
    )


# 명확한 역할 구분을 위한 YouTube Trend Agent 별칭 (기존 run_trend_agent 호환 유지)
run_youtube_trend_agent = run_trend_agent
