"""촬영 대본 PDF(Shooting Script Agent) 요청·응답 스키마.

최종 리포트 탭의 '대본 다운로드' 버튼이 화면의 스토리보드 장면을 그대로 보내면,
에이전트가 장면별 행동강령·멘트·화면 자막을 생성하고 PDF로 렌더링합니다.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from backend.schemas.risk import RiskReport


class StoryboardSceneInput(BaseModel):
    """프론트 스토리보드 한 장면 (최종 리포트에서 계산된 값)."""

    scene_no: int = Field(..., ge=1)
    time_range: str = Field(..., description="새 영상 기준 구간 (예: 0초–5초)")
    source_timecode: str = Field(default="", description="원본 근거 구간 (예: 01:20–01:25)")
    section_title: str = Field(default="")
    original_analysis: str = Field(default="", description="원본 장면 분석 (narrative_summary)")
    filming_reference: str = Field(default="", description="촬영안 참고 (visual_notes 기반)")
    original_utterance: str = Field(default="", description="원본 구간 나레이션/대사")
    keyframe_url: Optional[str] = Field(default=None, description="/media/... 키프레임 URL")
    keyframe_label: Optional[str] = Field(default=None)


class ShootingScriptRequest(BaseModel):
    """POST /api/shooting-script/pdf 요청."""

    category: str
    user_topic: Optional[str] = None
    video_title: str = ""
    channel_name: Optional[str] = None
    video_url: Optional[str] = None
    target_length_sec: int = Field(default=30, ge=5, le=1800)
    hook_type: str = ""
    hook_summary: str = ""
    success_factors: list[str] = Field(default_factory=list)
    tone_and_manner: Optional[str] = None
    target_audience: Optional[str] = None
    scenes: list[StoryboardSceneInput] = Field(..., min_length=1, max_length=20)
    risk_report: Optional[RiskReport] = Field(
        default=None, description="7단계 나락감지 결과 (멘트에서 위험 표현 회피에 사용)"
    )


class ShootingScene(BaseModel):
    """LLM이 생성하는 장면별 촬영 대본."""

    scene_no: int
    action_guide: list[str] = Field(
        default_factory=list, description="행동강령: 촬영 시 취할 구체적 행동·구도 (최대 3개)"
    )
    narration: str = Field(..., description="멘트: 실제로 말할 문장")
    caption: str = Field(..., description="화면 자막: 짧은 강조 문구")
    risk_note: Optional[str] = Field(
        default=None, description="이 장면에서 피해야 할 표현/행동 (나락감지 반영, 해당 시)"
    )


class ShootingScriptDraft(BaseModel):
    """LLM structured output 스키마 (이미지·타임코드는 코드에서 다시 붙임)."""

    title: str = Field(..., description="촬영 대본 제목")
    concept_summary: str = Field(..., description="영상 컨셉 1~2문장")
    scenes: list[ShootingScene]
    avoid_expressions: list[str] = Field(
        default_factory=list, description="나락감지 기반 전체 금지/주의 표현"
    )
    pre_shoot_checklist: list[str] = Field(default_factory=list)


class ShootingScript(BaseModel):
    """PDF 렌더링용 최종 대본 (입력 장면 메타 + LLM 생성 결과 병합)."""

    title: str
    concept_summary: str
    category: str
    user_topic: Optional[str] = None
    video_title: str = ""
    channel_name: Optional[str] = None
    target_length_sec: int = 30
    risk_level: Optional[str] = None
    scenes: list["ShootingScriptScene"]
    avoid_expressions: list[str] = Field(default_factory=list)
    pre_shoot_checklist: list[str] = Field(default_factory=list)
    model_used: Optional[str] = None
    is_mock: bool = False
    references: list[str] = Field(default_factory=list, description="RAG 근거 논문 목록 (RAG 대본일 때만)")


class ShootingScriptScene(BaseModel):
    scene_no: int
    time_range: str
    source_timecode: str = ""
    section_title: str = ""
    keyframe_url: Optional[str] = None
    keyframe_label: Optional[str] = None
    action_guide: list[str] = Field(default_factory=list)
    narration: str
    caption: str
    risk_note: Optional[str] = None
    citations: list[str] = Field(default_factory=list, description="장면 근거 인용 라벨 (예: Yang et al. (2022), p.10)")


ShootingScript.model_rebuild()
