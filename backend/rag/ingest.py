"""논문 PDF → 정제 텍스트 → 청크 → 임베딩 인덱스 생성.

실행:
    python -m backend.rag.ingest                 # 기본 폴더(바탕화면 rag_pipeline)
    python -m backend.rag.ingest --src D:/papers  # 폴더 지정
    python -m backend.rag.ingest --dry-run        # 임베딩 없이 청킹 결과만 확인
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import tiktoken
from pypdf import PdfReader

from backend.graph.config import config
from backend.rag.settings import embed_model, index_dir, load_manifest, source_dir

TARGET_TOKENS = 450
OVERLAP_SENTENCES = 2
MIN_CHUNK_TOKENS = 60

_ENC = tiktoken.get_encoding("cl100k_base")
_REF_HEADING = re.compile(r"\n\s*(References|REFERENCES|Bibliography|REFERENCES AND NOTES|Literature Cited)\s*\n")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\[\"“])")


@dataclass
class Chunk:
    chunk_id: str
    paper_id: str
    type: str
    short_cite: str
    title: str
    page_start: int
    page_end: int
    text: str
    n_tokens: int


def count_tokens(text: str) -> int:
    return len(_ENC.encode(text))


def _normalize_line(line: str) -> str:
    return re.sub(r"\d+", "#", line.strip().lower())


def extract_pages(pdf_path: Path) -> list[str]:
    """PDF 페이지 텍스트 추출 + 반복 머리글/바닥글 제거 + 하이픈 줄바꿈 복원 + 참고문헌 이후 제거."""
    raw_pages = [page.extract_text() or "" for page in PdfReader(str(pdf_path)).pages]

    # 40% 이상 페이지에 반복되는 짧은 줄은 머리글/바닥글로 간주
    line_counts: Counter[str] = Counter()
    for text in raw_pages:
        line_counts.update({_normalize_line(l) for l in text.splitlines() if 0 < len(l.strip()) < 120})
    threshold = max(2, int(len(raw_pages) * 0.4))
    boilerplate = {line for line, n in line_counts.items() if n >= threshold}

    cleaned: list[str] = []
    for text in raw_pages:
        lines = [l for l in text.splitlines() if _normalize_line(l) not in boilerplate]
        page = "\n".join(lines)
        page = re.sub(r"(\w)-\n(\w)", r"\1\2", page)  # tradi-\ntional → traditional
        cleaned.append(page)

    # 참고문헌: 마지막 References 제목 이후 제거 (본문 50% 이후에 있을 때만)
    joined = "\n".join(cleaned)
    matches = list(_REF_HEADING.finditer(joined))
    if matches and matches[-1].start() > len(joined) * 0.5:
        cut = matches[-1].start()
        result, offset = [], 0
        for page in cleaned:
            end = offset + len(page)
            if offset >= cut:
                break
            result.append(page[: max(0, cut - offset)] if end > cut else page)
            offset = end + 1
        cleaned = result

    return [re.sub(r"\s*\n\s*", " ", p).strip() for p in cleaned]


def _is_table_like(text: str) -> bool:
    """회귀표·통계표 위주 청크 판별 (숫자 비중이 높으면 검색 품질을 떨어뜨림)."""
    chars = [ch for ch in text if not ch.isspace()]
    if not chars:
        return True
    digit_ratio = sum(ch.isdigit() for ch in chars) / len(chars)
    return digit_ratio > 0.12


def chunk_paper(pdf_name: str, pages: list[str], meta: dict) -> list[Chunk]:
    """문장 단위로 누적해 TARGET_TOKENS 내외 청크 생성 (문장 2개 겹침)."""
    sentences: list[tuple[int, str]] = []
    for page_no, text in enumerate(pages, start=1):
        for sent in _SENT_SPLIT.split(text):
            sent = sent.strip()
            if len(sent) > 20:
                sentences.append((page_no, sent))

    chunks: list[Chunk] = []
    buf: list[tuple[int, str]] = []
    buf_tokens = 0

    def flush() -> None:
        if not buf:
            return
        text = " ".join(s for _, s in buf)
        n = count_tokens(text)
        if n < MIN_CHUNK_TOKENS and chunks:
            return
        if _is_table_like(text):
            return
        chunks.append(
            Chunk(
                chunk_id=f"{meta['paper_id']}-c{len(chunks) + 1:03d}",
                paper_id=meta["paper_id"],
                type=meta["type"],
                short_cite=meta["short_cite"],
                title=meta["title"],
                page_start=buf[0][0],
                page_end=buf[-1][0],
                text=text,
                n_tokens=n,
            )
        )

    for page_no, sent in sentences:
        t = count_tokens(sent)
        if buf and buf_tokens + t > TARGET_TOKENS:
            flush()
            buf = buf[-OVERLAP_SENTENCES:]
            buf_tokens = sum(count_tokens(s) for _, s in buf)
        buf.append((page_no, sent))
        buf_tokens += t
    flush()
    return chunks


def embed_texts(texts: list[str], batch_size: int = 64) -> np.ndarray:
    """OpenAI 임베딩 (L2 정규화된 float32 행렬 반환)."""
    from openai import OpenAI

    client = OpenAI(api_key=config.openai_api_key)
    vectors: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        resp = client.embeddings.create(model=embed_model(), input=texts[i : i + batch_size])
        vectors.extend(item.embedding for item in resp.data)
    arr = np.asarray(vectors, dtype=np.float32)
    arr /= np.linalg.norm(arr, axis=1, keepdims=True) + 1e-12
    return arr


def build_chunks(src: Path) -> tuple[list[Chunk], dict[str, str]]:
    manifest = load_manifest()
    all_chunks: list[Chunk] = []
    hashes: dict[str, str] = {}
    for pdf_name, meta in manifest.items():
        path = src / pdf_name
        if not path.is_file():
            print(f"[skip] {pdf_name} 없음")
            continue
        hashes[pdf_name] = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
        chunks = chunk_paper(pdf_name, extract_pages(path), meta)
        print(f"[ok] {pdf_name}: {len(chunks)} chunks, {sum(c.n_tokens for c in chunks)} tokens")
        all_chunks.extend(chunks)
    return all_chunks, hashes


def main() -> None:
    parser = argparse.ArgumentParser(description="논문 RAG 인덱스 생성")
    parser.add_argument("--src", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    src = args.src or source_dir()
    chunks, hashes = build_chunks(src)
    if not chunks:
        raise SystemExit(f"청크가 없습니다. 논문 폴더를 확인하세요: {src}")
    print(f"총 {len(chunks)} chunks / {sum(c.n_tokens for c in chunks)} tokens")
    if args.dry_run:
        return
    if not config.has_openai_key:
        raise SystemExit("OPENAI_API_KEY가 없어 임베딩을 만들 수 없습니다.")

    out = index_dir()
    out.mkdir(parents=True, exist_ok=True)
    (out / ".gitignore").write_text("*\n", encoding="utf-8")  # 논문 본문 청크는 저장소에 올리지 않음

    started = time.time()
    vectors = embed_texts([c.text for c in chunks])
    np.save(out / "embeddings.npy", vectors)
    with (out / "chunks.jsonl").open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(asdict(c), ensure_ascii=False) + "\n")
    (out / "meta.json").write_text(
        json.dumps(
            {
                "embed_model": embed_model(),
                "dims": int(vectors.shape[1]),
                "n_chunks": len(chunks),
                "target_tokens": TARGET_TOKENS,
                "source_hashes": hashes,
                "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"인덱스 저장 완료: {out} ({time.time() - started:.1f}s)")


if __name__ == "__main__":
    main()
