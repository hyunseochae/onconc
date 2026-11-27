"""RAG 경로·모델 설정 (config.py를 건드리지 않고 환경 변수로 관리)."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from backend.graph.config import config  # noqa: F401  (.env 로드 보장)

RAG_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = RAG_DIR / "papers.json"


def source_dir() -> Path:
    """논문 PDF 폴더 (기본: 바탕화면 rag_pipeline)."""
    return Path(os.getenv("ONCONC_RAG_SOURCE_DIR", str(Path.home() / "Desktop" / "rag_pipeline")))


def index_dir() -> Path:
    """임베딩 인덱스 저장 폴더 (git 제외)."""
    return Path(os.getenv("ONCONC_RAG_INDEX_DIR", str(RAG_DIR / "index")))


def embed_model() -> str:
    return os.getenv("ONCONC_RAG_EMBED_MODEL", "text-embedding-3-small")


def rerank_model() -> str:
    """검색어 변환·재정렬용 경량 모델 (생성 모델과 분리)."""
    return os.getenv("ONCONC_RAG_AUX_MODEL", config.llm_model)


@lru_cache(maxsize=1)
def load_manifest() -> dict[str, dict[str, Any]]:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
