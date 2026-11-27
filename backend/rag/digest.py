"""B. Long-context 비교군용 논문 요약본(digest) 생성.

각 논문 전문(참고문헌 제외)을 읽고 '대본 작성에 쓸 수 있는 발견'을 페이지와 함께 추출해
index/digest.json에 저장합니다. 각 발견은 인용 가능한 ID(p01-f01 …)를 가집니다.

실행: python -m backend.rag.digest
"""

from __future__ import annotations

import json
from functools import lru_cache

from pydantic import BaseModel, Field

from backend.graph.config import config
from backend.rag.ingest import extract_pages
from backend.rag.settings import index_dir, load_manifest, rerank_model, source_dir


class Finding(BaseModel):
    finding: str = Field(..., description="Concrete, practically usable finding in 1-2 sentences (English)")
    page: int = Field(..., ge=1, description="Page number where the finding is supported")
    applies_to: str = Field(..., description="hook / delivery / storytelling / audience / risk-avoidance / other")


class PaperDigest(BaseModel):
    findings: list[Finding]
    limitations: str = Field(..., description="Context/scope limits of the study in one sentence")


def _digest_paper(pdf_name: str, meta: dict) -> dict:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_openai import ChatOpenAI

    pages = extract_pages(source_dir() / pdf_name)
    body = "\n\n".join(f"[page {i}] {text}" for i, text in enumerate(pages, start=1) if text)
    llm = ChatOpenAI(model=rerank_model(), api_key=config.openai_api_key, temperature=0, timeout=180).with_structured_output(PaperDigest)
    result: PaperDigest = llm.invoke(
        [
            SystemMessage(
                content=(
                    "Extract 8-12 findings from this paper that a YouTube creator could apply when writing a shooting "
                    "script (hook, delivery, storytelling, audience relationship) or when avoiding backlash "
                    "(outrage, firestorm, polarization). Only include claims the paper actually supports, with the page. "
                    "Do not generalize beyond the study context."
                )
            ),
            HumanMessage(content=f"PAPER: {meta['short_cite']} — {meta['title']}\n\n{body}"),
        ]
    )
    return {
        "paper_id": meta["paper_id"],
        "type": meta["type"],
        "short_cite": meta["short_cite"],
        "title": meta["title"],
        "limitations": result.limitations,
        "findings": [
            {"finding_id": f"{meta['paper_id']}-f{i:02d}", **f.model_dump()} for i, f in enumerate(result.findings, start=1)
        ],
    }


def main() -> None:
    if not config.has_openai_key:
        raise SystemExit("OPENAI_API_KEY가 없어 요약본을 만들 수 없습니다.")
    digests = []
    for pdf_name, meta in load_manifest().items():
        if not (source_dir() / pdf_name).is_file():
            print(f"[skip] {pdf_name}")
            continue
        d = _digest_paper(pdf_name, meta)
        print(f"[ok] {pdf_name}: {len(d['findings'])} findings")
        digests.append(d)
    out = index_dir() / "digest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(digests, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장: {out}")


@lru_cache(maxsize=1)
def load_digest() -> list[dict]:
    path = index_dir() / "digest.json"
    if not path.is_file():
        raise FileNotFoundError(f"논문 요약본이 없습니다: {path} — `python -m backend.rag.digest`를 먼저 실행하세요.")
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
