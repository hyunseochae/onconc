"""RecommendRequest, VideoCandidate, RecommendResponse Pydantic 스키마."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class RecommendRequest(BaseModel):
    """1~2단계 사용자 입력 스키마."""

    category: str = Field(..., min_length=1, description="콘텐츠 카테고리 (필수)")
    benchmark_creator: Optional[str] = Field(
        default=None,
        description="벤치마킹할 크리에이터 채널명 (선택)",
    )
    user_topic: Optional[str] = Field(
        default=None,
        description="사용자가 만들고 싶은 콘텐츠 주제 (선택)",
    )
    max_results: int = Field(
        default=5,
        ge=1,
        le=10,
        description="추천받을 영상 개수",
    )


class VideoCandidate(BaseModel):
    """Trend Agent가 추천하는 개별 영상 정보."""

    video_id: str = Field(..., min_length=1, description="YouTube video ID")
    url: str = Field(..., min_length=1, description="YouTube 영상 URL")
    title: str = Field(..., min_length=1, description="영상 제목")
    channel_name: str = Field(..., min_length=1, description="채널명")
    thumbnail_url: Optional[str] = Field(default=None, description="썸네일 URL")
    published_at: Optional[str] = Field(default=None, description="업로드 일시 (ISO 문자열)")
    view_count: Optional[int] = Field(default=None, ge=0, description="조회수")
    duration_seconds: Optional[int] = Field(default=None, ge=0, description="영상 길이(초)")
    reason: str = Field(..., min_length=1, description="이 영상을 추천하는 이유")
    trend_keywords: list[str] = Field(
        default_factory=list,
        description="영상 관련 핵심 트렌드 키워드",
    )


class RecommendResponse(BaseModel):
    """POST /api/recommend 응답 스키마."""

    category: str
    benchmark_creator: Optional[str] = None
    user_topic: Optional[str] = None
    mode: Literal["trending", "creator"] = "trending"
    is_mock: bool = False
    videos: list[VideoCandidate] = Field(default_factory=list)
