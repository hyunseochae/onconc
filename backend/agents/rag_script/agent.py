"""RAG Script Agent: 같은 입력·같은 생성 모델로 근거 제공 방식만 바꾼 4개 비교군.

- baseline : 기존 shooting_script 에이전트 그대로 (논문 없음)
- longctx  : 논문 요약본(digest.json, 84개 발견) 전체를 프롬프트에 넣음  = "논문을 읽힌 LLM"
- rag      : 한국어 요청을 그대로 임베딩 검색 → top-8 청크                = Naive RAG
- hybrid   : 영어 쿼리 변환 + 전략/리스크 라우팅 + BM25·Dense RRF + LLM 재정렬 → 전략 4 + 리스크 4 = Hyper(Hybrid) RAG
"""

from __future__ import annotations

import logging
import time
from typing import Optional

from langchain_core.callbacks import get_usage_metadata_callback

from backend.agents.rag_script.prompts import EVIDENCE_BLOCK_TEMPLATE, RAG_SCRIPT_SYSTEM_PROMPT
from backend.agents.shooting_script import agent as shooting_agent
from backend.graph.config import config
from backend.rag.digest import load_digest
from backend.rag.query_builder import build_routed_queries, naive_query
from backend.rag.retriever import RetrievedChunk, dense_search, hybrid_search, llm_rerank
from backend.schemas.rag_script import (
    VARIANTS,
    EvidenceItem,
    RagScriptResult,
    RagShootingScriptDraft,
    UsageStat,
)
from backend.schemas.shooting_script import ShootingScript, ShootingScriptRequest

logger = logging.getLogger(__name__)

NAIVE_TOP_K = 8
HYBRID_CANDIDATES = 15
HYBRID_TOP_PER_ROUTE = 4


def _chunk_evidence(items: list[RetrievedChunk]) -> list[EvidenceItem]:
    return [
        EvidenceItem(evidence_id=r.chunk.chunk_id, cite_label=r.chunk.cite_label, text=r.chunk.text, route=r.route, score=r.score)
        for r in items
    ]


def _digest_evidence() -> list[EvidenceItem]:
    out = []
    for paper in load_digest():
        for f in paper["findings"]:
            out.append(
                EvidenceItem(
                    evidence_id=f["finding_id"],
                    cite_label=f"{paper['short_cite']}, p.{f['page']}",
                    text=f"{f['finding']} (scope: {paper['limitations']})",
                    route=paper["type"],
                )
            )
    return out


def gather_evidence(variant: str, request: ShootingScriptRequest) -> tuple[list[EvidenceItem], dict[str, list[str]]]:
    """비교군별 근거 수집. (근거 목록, 사용한 검색 쿼리)"""
    if variant == "longctx":
        return _digest_evidence(), {}
    if variant == "rag":
        q = naive_query(request)
        return _chunk_evidence(dense_search([q], k=NAIVE_TOP_K, route="naive")), {"naive": [q]}
    if variant == "hybrid":
        routed = build_routed_queries(request)
        evidence: list[RetrievedChunk] = []
        for route, queries in (("strategy", routed.strategy_queries), ("risk", routed.risk_queries)):
            candidates = hybrid_search(queries, k=HYBRID_CANDIDATES, types={route}, route=route)
            need = f"{route} guidance for a YouTube shooting script: " + "; ".join(queries)
            evidence += llm_rerank(need, candidates, HYBRID_TOP_PER_ROUTE)
        return _chunk_evidence(evidence), {"strategy": routed.strategy_queries, "risk": routed.risk_queries}
    raise ValueError(f"알 수 없는 variant: {variant}")


def _format_evidence(evidence: list[EvidenceItem]) -> str:
    groups: dict[str, list[EvidenceItem]] = {}
    for e in evidence:
        groups.setdefault(e.route or "general", []).append(e)
    titles = {"strategy": "성공 전략 근거", "risk": "리스크·반발 근거", "naive": "검색된 근거", "general": "근거"}
    blocks = []
    for route, items in groups.items():
        lines = "\n".join(f"[{e.evidence_id}] ({e.cite_label}) {e.text}" for e in items)
        blocks.append(f"## {titles.get(route, route)}\n{lines}")
    return EVIDENCE_BLOCK_TEMPLATE.format(evidence="\n\n".join(blocks))


def _invoke(model: str, request: ShootingScriptRequest, evidence: list[EvidenceItem]) -> RagShootingScriptDraft:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_openai import ChatOpenAI

    llm = ChatOpenAI(model=model, api_key=config.openai_api_key, timeout=150, max_retries=1).with_structured_output(
        RagShootingScriptDraft
    )
    result = llm.invoke(
        [
            SystemMessage(content=RAG_SCRIPT_SYSTEM_PROMPT),
            HumanMessage(content=shooting_agent._build_user_prompt(request) + _format_evidence(evidence)),
        ]
    )
    if not isinstance(result, RagShootingScriptDraft) or not result.scenes:
        raise ValueError("LLM이 유효한 RagShootingScriptDraft를 반환하지 않았습니다.")
    return result


def _usage(cb_usage: dict) -> dict[str, UsageStat]:
    return {
        model: UsageStat(
            input_tokens=int(u.get("input_tokens", 0)),
            output_tokens=int(u.get("output_tokens", 0)),
            total_tokens=int(u.get("total_tokens", 0)),
        )
        for model, u in cb_usage.items()
    }


def _attach_citations(
    request: ShootingScriptRequest, draft: RagShootingScriptDraft, evidence: list[EvidenceItem], model: str
) -> tuple[ShootingScript, list[str], int]:
    """LLM 인용 id를 검증(제공 목록에 있는 것만)하고 장면/참고문헌 라벨을 붙입니다."""
    valid = {e.evidence_id: e for e in evidence}
    script = shooting_agent._merge(request, draft, model_used=model, is_mock=False)  # type: ignore[arg-type]
    by_no = {s.scene_no: s for s in draft.scenes}
    cited: list[str] = []
    invalid = 0
    for scene in script.scenes:
        ids = by_no[scene.scene_no].evidence_ids if scene.scene_no in by_no else []
        good = [i for i in dict.fromkeys(ids) if i in valid]
        invalid += len(set(ids)) - len(good)
        scene.citations = list(dict.fromkeys(valid[i].cite_label for i in good))
        cited += good
    for use in draft.evidence_applied:
        if use.evidence_id in valid:
            cited.append(use.evidence_id)
        else:
            invalid += 1
    cited = list(dict.fromkeys(cited))
    script.references = sorted({valid[i].cite_label.split(", p")[0] for i in cited})
    return script, cited, invalid


def run_rag_script_agent(request: ShootingScriptRequest, variant: str = "hybrid") -> RagScriptResult:
    """비교군별 대본 생성 (동기 함수 — 라우트에서는 asyncio.to_thread로 호출)."""
    if variant not in VARIANTS:
        raise ValueError(f"variant는 {VARIANTS} 중 하나여야 합니다: {variant}")

    started = time.time()
    with get_usage_metadata_callback() as cb:
        if variant == "baseline":
            script = shooting_agent.run_shooting_script_agent(request)
            return RagScriptResult(
                variant=variant, script=script, usage_by_model=_usage(cb.usage_metadata), latency_sec=time.time() - started
            )

        if not config.has_openai_key:
            raise RuntimeError("RAG 대본은 OPENAI_API_KEY가 필요합니다.")
        evidence, queries = gather_evidence(variant, request)

        primary = shooting_agent.get_shooting_script_model()
        models = [primary] + ([config.llm_model] if config.llm_model != primary else [])
        last_error: Optional[Exception] = None
        for model in models:
            try:
                draft = _invoke(model, request, evidence)
                script, cited, invalid = _attach_citations(request, draft, evidence, model)
                return RagScriptResult(
                    variant=variant,
                    script=script,
                    evidence=evidence,
                    cited_ids=cited,
                    evidence_applied=[u for u in draft.evidence_applied if u.evidence_id in {e.evidence_id for e in evidence}],
                    invalid_citations=invalid,
                    queries=queries,
                    usage_by_model=_usage(cb.usage_metadata),
                    latency_sec=time.time() - started,
                )
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                logger.warning("RAG Script LLM 실패 (variant=%s, model=%s): %s", variant, model, exc)
    raise RuntimeError(f"RAG 대본 생성 실패 ({variant}): {last_error}")
