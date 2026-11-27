"""임베딩 인덱스 로드 (chunks.jsonl + embeddings.npy, 프로세스당 1회 캐시)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

import numpy as np

from backend.rag.settings import index_dir


@dataclass(frozen=True)
class StoredChunk:
    chunk_id: str
    paper_id: str
    type: str
    short_cite: str
    title: str
    page_start: int
    page_end: int
    text: str
    n_tokens: int

    @property
    def cite_label(self) -> str:
        pages = f"p.{self.page_start}" if self.page_start == self.page_end else f"pp.{self.page_start}-{self.page_end}"
        return f"{self.short_cite}, {pages}"


class RagIndex:
    def __init__(self, chunks: list[StoredChunk], vectors: np.ndarray, embed_model: str) -> None:
        if len(chunks) != vectors.shape[0]:
            raise ValueError("chunks.jsonl과 embeddings.npy 개수가 다릅니다. 인덱스를 다시 만드세요.")
        self.chunks = chunks
        self.vectors = vectors
        self.embed_model = embed_model
        self.by_id = {c.chunk_id: i for i, c in enumerate(chunks)}

    def type_mask(self, types: Optional[set[str]]) -> np.ndarray:
        if not types:
            return np.ones(len(self.chunks), dtype=bool)
        return np.array([c.type in types for c in self.chunks], dtype=bool)

    def get(self, chunk_id: str) -> Optional[StoredChunk]:
        i = self.by_id.get(chunk_id)
        return self.chunks[i] if i is not None else None


class RagIndexMissing(RuntimeError):
    pass


@lru_cache(maxsize=1)
def load_index() -> RagIndex:
    root = index_dir()
    chunks_path, vec_path, meta_path = root / "chunks.jsonl", root / "embeddings.npy", root / "meta.json"
    if not (chunks_path.is_file() and vec_path.is_file() and meta_path.is_file()):
        raise RagIndexMissing(f"RAG 인덱스가 없습니다: {root} — `python -m backend.rag.ingest`를 먼저 실행하세요.")
    chunks = [StoredChunk(**json.loads(line)) for line in chunks_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    return RagIndex(chunks, np.load(vec_path), meta["embed_model"])
