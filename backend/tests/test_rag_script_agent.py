"""RAG 모듈·RAG Script Agent·평가 유틸 단위 테스트 (API 키·인덱스 없이 실행)."""

from __future__ import annotations

import pytest

from backend.agents.rag_script import agent as rag_agent
from backend.eval.metrics import forbidden_phrases, rule_metrics
from backend.eval.stats import bootstrap_ci, min_achievable_p, paired_permutation_p
from backend.graph.config import GraphConfig
from backend.rag.bm25 import BM25, tokenize
from backend.rag.ingest import _is_table_like
from backend.schemas.rag_script import EvidenceItem, RagScene, RagShootingScriptDraft, EvidenceUse
from backend.services.pdf_renderer import render_shooting_script_pdf
from backend.tests.test_shooting_script_agent import _request


def test_bm25_ranks_keyword_match_first() -> None:
    docs = [
        "Methods: informed consent was obtained from participants.",
        "Moral outrage expressions increase after positive social feedback such as likes.",
        "Narrative transportation makes travel videos immersive.",
    ]
    scores = BM25(docs).scores("outrage social feedback")
    assert scores.index(max(scores)) == 1
    assert "outrag" in tokenize("outrage") or "outrage" in tokenize("outrage")


def test_table_like_chunks_are_filtered() -> None:
    assert _is_table_like("Intercept 1.83 <0.001 1.83 <0.001 0.56 0.12 0.44 0.31 0.98 0.002 1.1 2.2")
    assert not _is_table_like("Creators who address viewers directly build stronger parasocial relationships.")


def test_stats_helpers() -> None:
    mean, lo, hi = bootstrap_ci([1, 2, 3, 4, 5])
    assert lo <= mean <= hi and mean == 3
    assert min_achievable_p(5) == pytest.approx(0.0625)
    assert paired_permutation_p([1, 1, 1, 1, 1]) == pytest.approx(0.0625)
    assert paired_permutation_p([0, 0, 0]) is None


def _fake_evidence() -> list[EvidenceItem]:
    return [
        EvidenceItem(evidence_id="p01-c001", cite_label="Yang et al. (2022), p.10", text="Shorter videos get more views.", route="strategy"),
        EvidenceItem(evidence_id="p08-c002", cite_label="Gruber et al. (2020), p.3", text="Perceived norm violations trigger firestorms.", route="risk"),
    ]


def test_rag_agent_validates_citations_and_reports_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rag_agent, "config", GraphConfig(openai_api_key="sk-test"))
    monkeypatch.setattr(rag_agent, "gather_evidence", lambda variant, req: (_fake_evidence(), {"strategy": ["q"]}))
    req = _request()

    def fake_invoke(model, request, evidence):
        return RagShootingScriptDraft(
            title="t",
            concept_summary="c",
            scenes=[
                RagScene(scene_no=1, narration="짧게 핵심부터", caption="핵심", evidence_ids=["p01-c001", "p99-fake"]),
                RagScene(scene_no=2, narration="n2", caption="c2", risk_note="피할 것: 비하", evidence_ids=["p08-c002"]),
                RagScene(scene_no=3, narration="n3", caption="c3"),
            ],
            evidence_applied=[EvidenceUse(evidence_id="p08-c002", how_applied="주의 문구"), EvidenceUse(evidence_id="bogus", how_applied="x")],
        )

    monkeypatch.setattr(rag_agent, "_invoke", fake_invoke)
    result = rag_agent.run_rag_script_agent(req, "hybrid")

    assert result.cited_ids == ["p01-c001", "p08-c002"]
    assert result.invalid_citations == 2  # 지어낸 id 2개 제거
    assert result.script.scenes[0].citations == ["Yang et al. (2022), p.10"]
    assert result.script.references == ["Gruber et al. (2020)", "Yang et al. (2022)"]
    assert render_shooting_script_pdf(result.script).startswith(b"%PDF")

    metrics = rule_metrics(req, result)
    assert metrics["evidence_utilization"] == 1.0
    assert metrics["invalid_citations"] == 2
    assert metrics["scene_order_match"] == 1.0


def test_unknown_variant_rejected() -> None:
    with pytest.raises(ValueError):
        rag_agent.run_rag_script_agent(_request(), "magic")


def test_forbidden_phrases_come_from_risk_report() -> None:
    assert "진짜 미쳤습니다" in forbidden_phrases(_request())
