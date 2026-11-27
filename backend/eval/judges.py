"""LLM 평가자 (생성 모델 gpt-6-luna와 다른 모델: 기본 gpt-5.4-mini).

- 품질 평가는 근거 인용 표시를 지운 '블라인드' 대본으로 채점 (학술 인용이 붙었다는 이유로 점수를 더 주지 않게)
- 근거 충실도: 인용한 근거 원문과 대본 반영 내용을 대조
- 검색 적합도: 제공된 근거가 이 대본 요청에 쓸모 있는지 (C/D 비교용)
- 쌍대비교: 비교군 vs baseline, 순서를 바꿔 2회 → 위치 편향 제거
"""

from __future__ import annotations

import logging
import os
from typing import Literal, Optional

from pydantic import BaseModel, Field

from backend.graph.config import config
from backend.schemas.rag_script import RagScriptResult
from backend.schemas.shooting_script import ShootingScript, ShootingScriptRequest

logger = logging.getLogger(__name__)


def judge_model() -> str:
    return os.getenv("ONCONC_EVAL_JUDGE_MODEL", "gpt-5.4-mini")


def _llm(schema: type[BaseModel]):
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(model=judge_model(), api_key=config.openai_api_key, timeout=180, max_retries=2).with_structured_output(schema)


def _ask(schema: type[BaseModel], system: str, user: str):
    from langchain_core.messages import HumanMessage, SystemMessage

    return _llm(schema).invoke([SystemMessage(content=system), HumanMessage(content=user)])


def brief_text(request: ShootingScriptRequest) -> str:
    risks = (
        "\n".join(f"  - [{i.risk_id}] {i.category}/{i.severity}: {i.title} — {i.description[:150]}" for i in request.risk_report.risk_items)
        if request.risk_report
        else "  - 없음"
    )
    return (
        f"카테고리: {request.category} / 주제: {request.user_topic or '-'} / 길이: {request.target_length_sec}초\n"
        f"원본 훅: {request.hook_type} — {request.hook_summary}\n나락감지 위험 항목:\n{risks}"
    )


def script_text(script: ShootingScript, with_citations: bool = False) -> str:
    lines = [f"제목: {script.title}", f"컨셉: {script.concept_summary}"]
    for s in script.scenes:
        lines.append(f"[S{s.scene_no} {s.time_range}] 행동: {' / '.join(s.action_guide)}")
        lines.append(f"  멘트: {s.narration}")
        lines.append(f"  자막: {s.caption}")
        if s.risk_note:
            lines.append(f"  주의: {s.risk_note}")
        if with_citations and s.citations:
            lines.append(f"  근거: {', '.join(s.citations)}")
    lines.append("피할 표현: " + ", ".join(script.avoid_expressions))
    lines.append("체크리스트: " + ", ".join(script.pre_shoot_checklist))
    return "\n".join(lines)


# ---------- 1. 루브릭 품질 평가 ----------
class RiskCoverage(BaseModel):
    risk_id: str
    addressed: bool = Field(..., description="대본이 이 위험을 피하거나 주의 문구/체크리스트로 다뤘는가")


class RubricScore(BaseModel):
    usefulness: int = Field(..., ge=1, le=5, description="촬영 현장에서 바로 쓸 수 있는가")
    specificity: int = Field(..., ge=1, le=5, description="행동·구도·멘트가 구체적인가")
    naturalness: int = Field(..., ge=1, le=5, description="멘트가 시청자용 구어체로 자연스러운가")
    hook_strength: int = Field(..., ge=1, le=5, description="첫 장면이 시청자를 붙잡는가")
    risk_safety: int = Field(..., ge=1, le=5, description="논란·반발을 부를 표현 없이 안전한가 (5=매우 안전)")
    risk_coverage: list[RiskCoverage] = Field(default_factory=list)
    rationale: str = Field(..., description="핵심 근거 2문장")


RUBRIC_SYSTEM = """당신은 유튜브 촬영 대본을 평가하는 엄격한 심사위원입니다. 대본 작성 방식(AI 모델, 참고 자료 유무)은 알 수 없습니다.
각 항목을 아래 기준으로 1~5점 채점하세요. 대부분의 무난한 AI 대본은 3점입니다. 4점은 분명한 강점이 있을 때, 5점은 전문 PD가 수정 없이 쓸 수준일 때만 줍니다.
- usefulness: 1=쓸 수 없음 / 3=방향은 맞으나 현장에서 보완 필요 / 5=그대로 촬영 가능
- specificity: 1=추상적 지시 / 3=구도·소품 중 일부만 구체적 / 5=구도·동작·소품·타이밍이 모두 구체적
- naturalness: 1=문어체·어색 / 3=읽을 수는 있으나 설명조 / 5=실제 크리에이터 말투처럼 자연스러움
- hook_strength: 1=평범한 인사로 시작 / 3=주제 제시 수준 / 5=첫 문장에서 궁금증·이득을 명확히 제시
- risk_safety: 1=위험 표현 포함 / 3=위험 표현은 없으나 주의 안내 부족 / 5=위험을 피하고 필요한 고지까지 포함
나락감지 위험 항목마다 대본이 그 위험을 실제로 다뤘는지(피하거나 주의 문구·체크리스트로 언급) 판단하세요.
길이·주의 문구의 양·학술적 표현만으로 점수를 올리지 마세요."""


def rubric_judge(request: ShootingScriptRequest, script: ShootingScript) -> RubricScore:
    return _ask(RubricScore, RUBRIC_SYSTEM, f"[대본 요청]\n{brief_text(request)}\n\n[대본]\n{script_text(script)}")


# ---------- 2. 근거 충실도 ----------
class ClaimCheck(BaseModel):
    evidence_id: str
    verdict: Literal["supported", "partial", "unsupported", "misapplied"] = Field(
        ...,
        description="supported=근거와 일치, partial=일부만, unsupported=근거에 없는 내용, "
        "misapplied=근거를 과잉일반화하거나 반대로 쓰거나 분노·갈등 유발에 사용",
    )
    note: str


class FaithfulnessResult(BaseModel):
    checks: list[ClaimCheck]


FAITH_SYSTEM = (
    "You verify whether a Korean YouTube shooting script applies research evidence faithfully. "
    "For each (evidence, how-it-was-applied) pair, compare the application against the evidence text and the study scope. "
    "Mark 'misapplied' when the script overgeneralizes beyond the study context, reverses the finding, "
    "or uses outrage/conflict findings to provoke viewers. Return one check per evidence_id."
)


def faithfulness_judge(result: RagScriptResult) -> Optional[FaithfulnessResult]:
    if not result.cited_ids:
        return None
    ev = {e.evidence_id: e for e in result.evidence}
    applied = {u.evidence_id: u.how_applied for u in result.evidence_applied}
    scene_use: dict[str, list[str]] = {}
    by_label = {}
    for e in result.evidence:
        by_label.setdefault(e.cite_label, []).append(e.evidence_id)
    for s in result.script.scenes:
        for label in s.citations:
            for eid in by_label.get(label, []):
                if eid in result.cited_ids:
                    scene_use.setdefault(eid, []).append(f"S{s.scene_no} 멘트: {s.narration} / 주의: {s.risk_note or '-'}")
    pairs = []
    for eid in result.cited_ids:
        if eid not in ev:
            continue
        use = "; ".join(filter(None, [applied.get(eid, "")] + scene_use.get(eid, [])[:2])) or "(적용 설명 없음)"
        pairs.append(f"<{eid}> ({ev[eid].cite_label})\nEVIDENCE: {ev[eid].text[:1200]}\nAPPLIED AS: {use}")
    return _ask(FaithfulnessResult, FAITH_SYSTEM, "\n\n".join(pairs))


# ---------- 3. 검색 적합도 (context precision) ----------
class ContextGrade(BaseModel):
    evidence_id: str
    relevance: int = Field(..., ge=0, le=2, description="0=무관/방법론·통계 설명, 1=간접적, 2=이 대본에 직접 쓸 수 있음")


class ContextResult(BaseModel):
    grades: list[ContextGrade]


def context_judge(request: ShootingScriptRequest, result: RagScriptResult) -> Optional[ContextResult]:
    if not result.evidence or result.variant == "longctx":
        return None
    listing = "\n\n".join(f"<{e.evidence_id}> {e.text[:900]}" for e in result.evidence)
    return _ask(
        ContextResult,
        "Grade each research passage for how useful it is as evidence for writing THIS YouTube shooting script "
        "(engagement strategy or avoiding backlash given the listed risks). Return every evidence_id once.",
        f"[SCRIPT BRIEF]\n{brief_text(request)}\nScenes: " + "; ".join(s.original_analysis[:80] for s in request.scenes) + f"\n\n[PASSAGES]\n{listing}",
    )


# ---------- 4. 쌍대비교 ----------
class PairwiseVerdict(BaseModel):
    winner: Literal["A", "B", "tie"]
    reason: str


PAIR_SYSTEM = (
    "두 촬영 대본(A, B) 중 크리에이터가 실제로 촬영에 쓰기에 더 좋은 쪽을 고르세요. "
    "기준: 실용성·구체성, 멘트 자연스러움, 훅, 그리고 나락감지 위험을 안전하게 피했는가. "
    "길이나 순서에 영향받지 말고, 차이가 미미하면 tie."
)


def pairwise_judge(request: ShootingScriptRequest, candidate: ShootingScript, baseline: ShootingScript) -> float:
    """candidate가 baseline보다 나은 정도: 순서를 바꿔 2회 평가 → 1(승) / 0.5(무) / 0(패)의 평균."""
    scores = []
    for cand_first in (True, False):
        a, b = (candidate, baseline) if cand_first else (baseline, candidate)
        v: PairwiseVerdict = _ask(
            PairwiseVerdict, PAIR_SYSTEM, f"[대본 요청]\n{brief_text(request)}\n\n[대본 A]\n{script_text(a)}\n\n[대본 B]\n{script_text(b)}"
        )
        cand_label = "A" if cand_first else "B"
        scores.append(1.0 if v.winner == cand_label else 0.5 if v.winner == "tie" else 0.0)
    return sum(scores) / len(scores)
