"""KeyframeMeta, HookAnalysis, SectionBreakdown, PotentialRiskHint, AnalysisReport Pydantic 스키마."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from backend.schemas.discovery import VideoCandidate


class KeyframeMeta(BaseModel):
    """추출된 개별 키프레임 메타데이터 (Pass-by-Reference 전용, 이미지 바이너리 미포함)."""

    frame_id: str = Field(..., description="프레임 식별자 (예: frame_001)")
    timestamp_sec: float = Field(..., ge=0.0, description="타임스탬프(초)")
    timestamp_label: str = Field(..., description="MM:SS 형식 타임스탬프")
    scene_index: int = Field(..., ge=0, description="장면 전환 인덱스")
    image_url: str = Field(..., description="정적 서빙 경로 (/media/{video_id}/frames/frame_001.jpg)")
    width: Optional[int] = Field(default=None, ge=1)
    height: Optional[int] = Field(default=None, ge=1)


class TranscriptSegment(BaseModel):
    """원본 영상에서 추출한 대사 구간."""

    start_sec: float = Field(..., ge=0.0)
    timecode: str
    text: str


class HookAnalysis(BaseModel):
    """영상 초반 훅(0~15초 내외) 분석."""

    duration_sec: float = Field(default=15.0, ge=0.0, description="초반 훅 구간 길이(초)")
    hook_type: str = Field(..., description="훅 유형 (질문형, 반전형, 결과 선공개형 등)")
    summary: str = Field(..., description="초반 훅 전개 요약")
    visual_elements: list[str] = Field(
        default_factory=list,
        description="초반 시각적 장치 (큰 자막, 빠른 컷 전환, 클로즈업 등)",
    )
    retention_drivers: list[str] = Field(
        default_factory=list,
        description="이탈을 막는 핵심 몰입 장치",
    )
    keyframe_urls: list[str] = Field(
        default_factory=list,
        description="초반 훅 근거 키프레임 URL 목록",
    )


class SectionBreakdown(BaseModel):
    """영상 구간별 구성·연출 분석."""

    section_title: str = Field(..., description="구간 제목")
    start_sec: float = Field(..., ge=0.0)
    end_sec: float = Field(..., ge=0.0)
    timecode: str = Field(..., description="예: 00:00 - 00:15")
    narrative_summary: str = Field(..., description="구간 내용 및 화법 요약")
    editing_style: str = Field(default="", description="편집/컷 전환/자막 특징")
    visual_notes: str = Field(default="", description="VLM 시각 분석 소견")
    keyframe_urls: list[str] = Field(default_factory=list)


class PotentialRiskHint(BaseModel):
    """Analysis Agent가 1차 관찰한 잠재 리스크 힌트 (7번 Risk Agent로 전달)."""

    category: str = Field(..., description="잠재 리스크 분야 (뒷광고, 저작권, 초상권, 혐오, 허위정보, 안전 등)")
    timestamp_sec: Optional[float] = Field(default=None, ge=0.0)
    timecode: Optional[str] = Field(default=None)
    description: str = Field(..., description="리스크 의심 사유")
    evidence_frame_url: Optional[str] = Field(
        default=None,
        description="근거 키프레임 URL (/media/...)",
    )
    severity_hint: Literal["low", "medium", "high"] = "medium"


class AnalysisReport(BaseModel):
    """5번 Analysis Agent 최종 구조화 출력."""

    video_id: str
    video_url: str
    video_title: str
    channel_name: str = ""
    view_count: Optional[int] = Field(default=None, ge=0, description="조회수")
    like_count: Optional[int] = Field(default=None, ge=0, description="좋아요 수")
    comment_count: Optional[int] = Field(default=None, ge=0, description="전체 댓글 수")
    analyzed_comment_count: int = Field(default=0, ge=0, description="요약에 반영된 좋아요 상위 댓글 수")
    transcript_source: Literal["youtube_transcript", "whisper_stt", "unavailable"] = "youtube_transcript"
    transcript_summary: str = Field(..., description="전체 대본/발화 요약")
    transcript_text: str = Field(default="", description="확보된 원본 영상 전체 자막/대사 원문")
    clean_script_lines: list[str] = Field(
        default_factory=list,
        description="원본 영상의 실제 발화를 한 문장(자연스러운 호흡) 단위로 정리한 대본 문장 목록",
    )
    transcript_segments: list[TranscriptSegment] = Field(default_factory=list, description="원본 대사 타임라인")
    target_audience: str = Field(default="", description="예상 타깃 시청자층")
    tone_and_manner: str = Field(default="", description="화법 및 전반적 톤앤매너")
    hook_analysis: HookAnalysis
    sections: list[SectionBreakdown] = Field(default_factory=list)
    editing_patterns: list[str] = Field(default_factory=list, description="반복적으로 쓰인 편집·연출 패턴")
    trend_relations: list[str] = Field(
        default_factory=list,
        description="이 영상이 어떤 최신 콘텐츠·유튜브 트렌드와 연관되어 있는지 설명",
    )
    success_factors: list[str] = Field(default_factory=list, description="조회수/반응을 이끈 성공 요인")
    audience_reaction_summary: str = Field(default="", description="인기 댓글 기반 시청자 반응 요약")
    potential_risk_hints: list[PotentialRiskHint] = Field(default_factory=list)
    keyframes: list[KeyframeMeta] = Field(default_factory=list)
    vlm_calls_used: int = Field(default=0, ge=0, le=12)
    vlm_calls_budget: int = Field(default=2, ge=1, le=12)


class AnalyzeRequest(BaseModel):
    """POST /api/analyze 요청 스키마 (4단계 사용자 선택 영상 + 컨텍스트)."""

    selected_video: VideoCandidate
    category: str = Field(default="크리에이터 벤치마킹")
    benchmark_creator: Optional[str] = None
    user_topic: Optional[str] = None
