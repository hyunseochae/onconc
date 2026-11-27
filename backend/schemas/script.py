"""ScriptSection, GeneratedScript Pydantic 스키마."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class ScriptSection(BaseModel):
    """벤치마킹 대본 및 비쥬얼 스토리보드의 개별 타임코드 구간."""

    section_title: str = Field(..., description="구간 제목 (예: 오프닝 훅)")
    timecode: str = Field(..., description="예: 00:00 - 00:15")
    purpose: str = Field(default="", description="구간 역할 (훅, 문제제기, 전개, 클라이맥스, CTA)")
    narration: str = Field(..., description="실제 읽을 나레이션 / 대사")
    subtitle_text: str = Field(
        default="",
        description="화면에 표시할 핵심 자막 문구 (스토리보드용 1~2줄)",
    )
    reference_frame_url: Optional[str] = Field(
        default=None,
        description="비쥬얼 스토리보드용 참고 키프레임 이미지 URL (/media/...)",
    )
    shooting_guide: str = Field(..., description="촬영 가이드 (구도, 소품, 표정, 배경)")
    editing_guide: str = Field(..., description="편집 가이드 (자막, 컷 전환, BGM, 효과음)")
    benchmark_reference: Optional[str] = Field(
        default=None,
        description="원본 분석 리포트에서 차용한 벤치마킹 포인트",
    )


class GeneratedScript(BaseModel):
    """6번 Script Agent 최종 구조화 출력."""

    title_ideas: list[str] = Field(default_factory=list, description="추천 제목 후보 3개 내외")
    thumbnail_copy: str = Field(default="", description="썸네일 문구 및 비주얼 제안")
    concept_summary: str = Field(..., description="새 콘텐츠 기획 컨셉 요약")
    target_duration: str = Field(default="3~5분", description="목표 러닝타임")
    applied_benchmark_points: list[str] = Field(
        default_factory=list,
        description="원본 영상에서 반영한 핵심 벤치마킹 요소",
    )
    sections: list[ScriptSection] = Field(default_factory=list)
    cta_closing: str = Field(default="", description="마무리 구독/댓글 유도 멘트")
    is_mock: bool = False
