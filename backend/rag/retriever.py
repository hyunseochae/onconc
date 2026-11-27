"""Dense / Hybrid(BM25+Dense, RRF) 검색 + LLM 재정렬."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional

import numpy as np
from pydantic import BaseModel, Field

from backend.graph.config import config
from backend.rag.bm25 import BM25
from backend.rag.settings import rerank_model
from backend.rag.store import RagIndex, StoredChunk, load_index

logger = logging.getLogger(__name__)
RRF_K = 60


@dataclass
class RetrievedChunk:
    chunk: StoredChunk
    score: float
    route: str = ""  # strategy / risk / naive
    queries: list[str] = field(default_factory=list)


def embed_queries(queries: list[str], index: Optional[RagIndex] = None) -> np.ndarray:
    from openai import OpenAI

    index = index or load_index()
    client = OpenAI(api_key=config.openai_api_key)
    resp = client.embeddings.create(model=index.embed_model, input=queries)
    arr = np.asarray([d.embedding for d in resp.data], dtype=np.float32)
    arr /= np.linalg.norm(arr, axis=1, keepdims=True) + 1e-12
    return arr


@lru_cache(maxsize=1)
def _bm25() -> BM25:
    return BM25(c.text for c in load_index().chunks)


def _ranked(scores: np.ndarray, mask: np.ndarray, k: int) -> list[int]:
    scores = np.where(mask, scores, -np.inf)
    order = np.argsort(-scores)[:k]
    return [int(i) for i in order if np.isfinite(scores[i])]


def dense_search(queries: list[str], k: int = 8, types: Optional[set[str]] = None, route: str = "") -> list[RetrievedChunk]:
    """임베딩 코사인 유사도 검색 (여러 쿼리는 최대값으로 합산)."""
    index = load_index()
    sims = index.vectors @ embed_queries(queries, index).T  # (n_chunks, n_queries)
    best = sims.max(axis=1)
    return [RetrievedChunk(index.chunks[i], float(best[i]), route, queries) for i in _ranked(best, index.type_mask(types), k)]


def hybrid_search(
    queries: list[str],
    k: int = 20,
    types: Optional[set[str]] = None,
    route: str = "",
    per_list: int = 30,
) -> list[RetrievedChunk]:
    """쿼리별 Dense·BM25 순위를 Reciprocal Rank Fusion으로 합칩니다."""
    index = load_index()
    mask = index.type_mask(types)
    qvecs = embed_queries(queries, index)
    bm25 = _bm25()
    fused: dict[int, float] = {}
    for qi, query in enumerate(queries):
        dense_rank = _ranked(index.vectors @ qvecs[qi], mask, per_list)
        bm_rank = _ranked(np.asarray(bm25.scores(query), dtype=np.float32), mask, per_list)
        for ranking in (dense_rank, bm_rank):
            for rank, i in enumerate(ranking):
                fused[i] = fused.get(i, 0.0) + 1.0 / (RRF_K + rank + 1)
    top = sorted(fused.items(), key=lambda x: -x[1])[:k]
    return [RetrievedChunk(index.chunks[i], s, route, queries) for i, s in top]


class _RerankItem(BaseModel):
    chunk_id: str
    relevance: int = Field(..., ge=0, le=3, description="0=무관, 1=약함, 2=관련, 3=직접 근거")


class _RerankResult(BaseModel):
    items: list[_RerankItem]


def llm_rerank(need: str, candidates: list[RetrievedChunk], top_n: int) -> list[RetrievedChunk]:
    """경량 LLM으로 후보 청크의 '대본 근거로서의 관련성'을 0~3점 채점해 재정렬 (실패 시 기존 순서 유지)."""
    if not candidates or not config.has_openai_key:
        return candidates[:top_n]
    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI

        llm = ChatOpenAI(model=rerank_model(), api_key=config.openai_api_key, temperature=0, timeout=60).with_structured_output(_RerankResult)
        listing = "\n\n".join(f"[{c.chunk.chunk_id}] ({c.chunk.short_cite}) {c.chunk.text[:900]}" for c in candidates)
        result = llm.invoke(
            [
                SystemMessage(
                    content=(
                        "You grade research-paper passages as evidence for writing a YouTube shooting script. "
                        "Score each passage 0-3 for how directly it supports the stated need "
                        "(3 = concrete finding usable as guidance, 0 = unrelated, methods/stats boilerplate). "
                        "Return every chunk_id exactly once."
                    )
                ),
                HumanMessage(content=f"NEED: {need}\n\nPASSAGES:\n{listing}"),
            ]
        )
        scores = {item.chunk_id: item.relevance for item in result.items}
        ranked = sorted(candidates, key=lambda c: (-scores.get(c.chunk.chunk_id, 0), -c.score))
        kept = [c for c in ranked if scores.get(c.chunk.chunk_id, 0) >= 1] or ranked
        for c in kept:
            c.score = float(scores.get(c.chunk.chunk_id, 0))
        return kept[:top_n]
    except Exception as exc:  # noqa: BLE001
        logger.warning("RAG rerank 실패, RRF 순서 유지: %s", exc)
        return candidates[:top_n]
