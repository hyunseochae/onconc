"""RecommendRequest, VideoCandidate, RecommendResponse Pydantic 스키마."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator


VideoFormat = Literal["shorts", "longform", "all"]


class TotalTrendRequest(BaseModel):
    """사용자 입력부 Total Trend Agent 요청 스키마."""

    category: str = Field(..., min_length=1, description="콘텐츠 카테고리 (필수)")
    video_format: VideoFormat = Field(
        default="all",
        description="목표 콘텐츠 포맷 (shorts: 1분 이내 / longform: 3분 이상 / all: 전체)",
    )
    benchmark_creator: Optional[str] = Field(
        default=None,
        description="벤치마킹 크리에이터 채널명 (선택)",
    )
    user_topic: Optional[str] = Field(
        default=None,
        description="관심 키워드 또는 내 콘텐츠 주제 초안 (선택)",
    )
    max_trends: int = Field(
        default=5,
        ge=1,
        le=8,
        description="탐색할 트렌드 주제 개수",
    )


class TrendEvidence(BaseModel):
    """Total Trend Agent가 실제로 수집한 트렌드 근거 원문(기사·최근 유튜브 영상·급상승 검색어)."""

    source_type: Literal["youtube_recent", "youtube_popular", "google_news", "google_trends"]
    title: str
    url: Optional[str] = None
    metric: Optional[str] = None


class TrendTopicItem(BaseModel):
    """Total Trend Agent가 제안하는 개별 트렌드 주제."""

    trend_id: str = Field(..., description="트렌드 식별자 (예: TREND-01)")
    keyword: str = Field(..., min_length=1, description="화면에 보여줄 핵심 트렌드 주제")
    search_query: str = Field(
        default="",
        description="YouTube 검색에 최적화된 2~4단어 짧은 핵심 검색어 (예: 가성비 키보드 비교)",
    )
    category_fit: str = Field(default="", description="입력 카테고리와의 연관성")
    summary: str = Field(..., min_length=1, description="현재 주목받는 이유 요약")
    suggested_angle: str = Field(..., min_length=1, description="내 콘텐츠 주제로 바로 쓸 기획 각도")
    source_signals: list[str] = Field(
        default_factory=list,
        description="트렌드 근거 신호 태그 (예: YouTube 최근 30일, Google News, Google Trends)",
    )
    evidences: list[TrendEvidence] = Field(
        default_factory=list,
        description="실제 수집된 근거 출처 목록 (URL/제목/지표 — LLM 생성 금지, 실수집 데이터만 매핑)",
    )
    heat_score: int = Field(default=80, ge=1, le=100, description="트렌드 화제성 지수 (1~100)")


class TotalTrendResponse(BaseModel):
    """POST /api/trends 응답 스키마."""

    category: str
    user_topic: Optional[str] = None
    overall_trend_brief: str = Field(..., description="현재 카테고리 전반의 트렌드 핵심 요약")
    trends: list[TrendTopicItem] = Field(default_factory=list)
    is_mock: bool = False
    message: Optional[str] = Field(default=None, description="입력 오류 또는 안내 메시지")


class RecommendRequest(BaseModel):
    """1~2단계 YouTube Trend Agent 사용자 입력 스키마."""

    category: Optional[str] = Field(
        default=None,
        description="콘텐츠 카테고리 (크리에이터 또는 주제 입력 시 선택)",
    )
    video_format: VideoFormat = Field(
        default="all",
        description="목표 콘텐츠 포맷 (shorts: 1분 이내 / longform: 3분 이상 / all: 전체)",
    )
    benchmark_creator: Optional[str] = Field(
        default=None,
        description="벤치마킹할 크리에이터 채널명 (선택)",
    )
    user_topic: Optional[str] = Field(
        default=None,
        description="사용자가 만들고 싶은 콘텐츠 주제 (선택)",
    )
    selected_trend: Optional[str] = Field(
        default=None,
        description="Total Trend Agent에서 사용자가 선택한 트렌드 키워드 (선택)",
    )
    search_query: Optional[str] = Field(
        default=None,
        description="YouTube 검색에 바로 쓸 짧은 핵심 검색어 (선택)",
    )
    max_results: int = Field(
        default=5,
        ge=1,
        le=10,
        description="추천받을 유튜브 영상 개수",
    )

    @model_validator(mode="after")
    def _ensure_search_anchor(self) -> "RecommendRequest":
        has_any = any(
            bool((v or "").strip())
            for v in (self.category, self.benchmark_creator, self.user_topic, self.search_query)
        )
        if not has_any:
            raise ValueError("카테고리, 벤치마킹 크리에이터, 또는 콘텐츠 주제 중 하나 이상을 입력해 주세요.")
        return self


class VideoCandidate(BaseModel):
    """Trend Agent가 추천하는 개별 영상 정보."""

    video_id: str = Field(..., min_length=1, description="YouTube video ID")
    url: str = Field(..., min_length=1, description="YouTube 영상 URL")
    title: str = Field(..., min_length=1, description="영상 제목")
    channel_name: str = Field(..., min_length=1, description="채널명")
    thumbnail_url: Optional[str] = Field(default=None, description="썸네일 URL")
    published_at: Optional[str] = Field(default=None, description="업로드 일시 (ISO 문자열)")
    view_count: Optional[int] = Field(default=None, ge=0, description="조회수")
    like_count: Optional[int] = Field(default=None, ge=0, description="좋아요 수(공개된 경우)")
    comment_count: Optional[int] = Field(default=None, ge=0, description="댓글 수(공개된 경우)")
    channel_subscriber_count: Optional[int] = Field(default=None, ge=0, description="채널 구독자 수")
    outlier_ratio: Optional[float] = Field(default=None, ge=0.0, description="구독자 대비 조회수 배수 (떡상 지수)")
    like_rate: Optional[float] = Field(default=None, ge=0.0, description="좋아요율 (%)")
    quality_score: Optional[int] = Field(default=None, ge=0, le=100, description="종합 벤치마킹 퀄리티 점수")
    duration_seconds: Optional[int] = Field(default=None, ge=0, description="영상 길이(초)")
    reason: str = Field(..., min_length=1, description="이 영상을 추천하는 이유")
    trend_keywords: list[str] = Field(
        default_factory=list,
        description="영상 관련 핵심 트렌드 키워드",
    )


class RecommendResponse(BaseModel):
    """POST /api/recommend 응답 스키마."""

    category: str = ""
    video_format: VideoFormat = "all"
    benchmark_creator: Optional[str] = None
    user_topic: Optional[str] = None
    mode: Literal["trending", "creator"] = "trending"
    is_mock: bool = False
    search_query_used: Optional[str] = Field(default=None, description="실제 YouTube 검색에 사용한 핵심 쿼리")
    message: Optional[str] = Field(default=None, description="검색 결과 없음·입력 오류 안내 메시지")
    videos: list[VideoCandidate] = Field(default_factory=list)
