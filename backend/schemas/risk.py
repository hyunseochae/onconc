"""RiskItem(evidence_frame_url 포함), SimulatedComment, Mitigation, RiskReport Pydantic 스키마."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

RiskCategory = Literal[
    "뒷광고/표시광고",
    "저작권",
    "초상권/개인정보",
    "혐오/비하/차별",
    "허위/과장 정보",
    "안전/위험행동",
    "기타 논란",
]


class RiskItem(BaseModel):
    """감지된 개별 논란/리스크 항목."""

    risk_id: str = Field(..., description="리스크 식별자 (예: RISK-01)")
    category: RiskCategory = Field(..., description="리스크 카테고리")
    severity: Literal["low", "medium", "high", "critical"] = Field(..., description="심각도")
    source: Literal["original_video", "generated_script", "both"] = Field(
        ...,
        description="리스크 출처 (원본 영상 / 생성 대본 / 둘 다)",
    )
    title: str = Field(..., description="리스크 요약 제목")
    description: str = Field(..., description="구체적 문제 설명 및 논란 가능성")
    timecode: Optional[str] = Field(default=None, description="관련 타임코드")
    script_excerpt: Optional[str] = Field(default=None, description="문제가 되는 대본/발화 발췌")
    evidence_frame_url: Optional[str] = Field(
        default=None,
        description="근거 키프레임 정적 URL (/media/{video_id}/frames/...)",
    )
    policy_or_law_ref: Optional[str] = Field(
        default=None,
        description="관련 법령, 플랫폼 정책 또는 논란 사례 근거",
    )


class SimulatedComment(BaseModel):
    """업로드 후 예상되는 비판/악플 시뮬레이션."""

    persona: str = Field(..., description="예상 댓글 작성자 유형")
    comment: str = Field(..., description="예상 댓글 내용")
    trigger_point: str = Field(..., description="댓글을 촉발한 장면 또는 대본 요소")
    expected_sentiment: Literal["critical", "sarcastic", "angry", "skeptical"] = "critical"


class Mitigation(BaseModel):
    """감지된 리스크에 대한 구체적 수정 대안."""

    issue_ref: str = Field(..., description="대상 risk_id 또는 리스크 제목")
    action_type: Literal[
        "rewrite_script",
        "add_disclaimer",
        "blur_or_cut",
        "fact_check",
        "license_check",
        "safety_warning",
    ] = "rewrite_script"
    before_example: Optional[str] = Field(default=None, description="수정 전 표현/장면")
    after_example: Optional[str] = Field(default=None, description="수정 후 권장 표현/장면")
    guidance: str = Field(..., description="실행 가능한 수정 가이드")


class RiskReport(BaseModel):
    """7번 Risk Agent 최종 구조화 출력."""

    overall_risk_score: int = Field(..., ge=0, le=100, description="종합 위험도 점수 (0~100)")
    risk_level: Literal["safe", "caution", "warning", "danger"] = Field(..., description="종합 위험 등급")
    summary: str = Field(..., description="전체 리스크 진단 요약")
    risk_items: list[RiskItem] = Field(default_factory=list)
    simulated_comments: list[SimulatedComment] = Field(default_factory=list)
    mitigations: list[Mitigation] = Field(default_factory=list)
    pre_upload_checklist: list[str] = Field(
        default_factory=list,
        description="업로드 전 최종 체크리스트",
    )
