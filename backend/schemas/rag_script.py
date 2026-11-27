"""논문 근거 RAG 대본 에이전트 스키마 (비교군: baseline / longctx / rag / hybrid)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from backend.schemas.shooting_script import ShootingScene, ShootingScript

Variant = Literal["baseline", "longctx", "rag", "hybrid"]
VARIANTS: tuple[str, ...] = ("baseline", "longctx", "rag", "hybrid")


class RagScene(ShootingScene):
    evidence_ids: list[str] = Field(
        default_factory=list, description="이 장면의 멘트/행동/주의가 근거로 삼은 evidence id (제공된 목록에서만)"
    )


class EvidenceUse(BaseModel):
    evidence_id: str
    how_applied: str = Field(..., description="대본 어디에 어떻게 반영했는지 한 문장")


class RagShootingScriptDraft(BaseModel):
    """LLM structured output (ShootingScriptDraft + 근거 인용)."""

    title: str
    concept_summary: str
    scenes: list[RagScene]
    avoid_expressions: list[str] = Field(default_factory=list)
    pre_shoot_checklist: list[str] = Field(default_factory=list)
    evidence_applied: list[EvidenceUse] = Field(default_factory=list)


class EvidenceItem(BaseModel):
    evidence_id: str
    cite_label: str
    text: str
    route: str = ""
    score: Optional[float] = None


class UsageStat(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0


class RagScriptResult(BaseModel):
    """에이전트 실행 결과 + 평가용 추적 정보."""

    variant: str
    script: ShootingScript
    evidence: list[EvidenceItem] = Field(default_factory=list, description="프롬프트에 제공된 근거")
    cited_ids: list[str] = Field(default_factory=list, description="대본이 실제 인용한 근거 id (유효한 것만)")
    evidence_applied: list[EvidenceUse] = Field(default_factory=list)
    invalid_citations: int = 0
    queries: dict[str, list[str]] = Field(default_factory=dict)
    usage_by_model: dict[str, UsageStat] = Field(default_factory=dict)
    latency_sec: float = 0.0
