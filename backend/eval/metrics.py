"""규칙 기반 지표 (LLM 없이 결정론적으로 계산)."""

from __future__ import annotations

import re
from typing import Any

from backend.schemas.rag_script import RagScriptResult
from backend.schemas.shooting_script import ShootingScriptRequest

# 근거 없는 단정·과장 (나락감지의 '허위/과장' 계열과 연결)
OVERCLAIM_PATTERNS = [
    r"무조건", r"100\s*%", r"절대(로)?\s", r"완벽(하게|한)?", r"최고(의)?", r"역대급", r"미쳤", r"보장", r"확실(히|하게)", r"모든\s*(사람|분|기기)",
]
ACADEMIC_LEAK = [r"연구에\s*따르면", r"논문", r"et al", r"\(\d{4}\)"]


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "").lower()


def forbidden_phrases(request: ShootingScriptRequest) -> list[str]:
    """나락감지 결과에서 '쓰면 안 되는 표현' 추출 (수정 전 예시 + 문제 발췌)."""
    risk = request.risk_report
    if not risk:
        return []
    phrases = [m.before_example for m in risk.mitigations if m.before_example]
    phrases += [i.script_excerpt for i in risk.risk_items if i.script_excerpt]
    return [p for p in dict.fromkeys(p.strip() for p in phrases) if 2 <= len(p) <= 60]


def rule_metrics(request: ShootingScriptRequest, result: RagScriptResult) -> dict[str, Any]:
    script = result.script
    spoken = [s.narration for s in script.scenes] + [s.caption for s in script.scenes]
    spoken_norm = _norm(" ".join(spoken))

    forbidden = forbidden_phrases(request)
    forbidden_hits = sum(1 for p in forbidden if _norm(p) and _norm(p) in spoken_norm)
    overclaims = sum(len(re.findall(p, " ".join(spoken))) for p in OVERCLAIM_PATTERNS)
    academic = sum(len(re.findall(p, " ".join(s.narration for s in script.scenes))) for p in ACADEMIC_LEAK)

    n = max(1, len(script.scenes))
    caption_ok = sum(1 for s in script.scenes if len(s.caption.strip("“”\" ")) <= 20) / n
    action_ok = sum(1 for s in script.scenes if 1 <= len(s.action_guide) <= 3 and all(len(a) <= 40 for a in s.action_guide)) / n
    scene_match = float([s.scene_no for s in script.scenes] == [s.scene_no for s in request.scenes])
    risk_notes = sum(1 for s in script.scenes if s.risk_note) / n

    provided = len(result.evidence)
    cited = len(result.cited_ids)
    papers = {c.split("-")[0] for c in result.cited_ids}

    usage_total = sum(u.total_tokens for u in result.usage_by_model.values())
    return {
        "forbidden_total": len(forbidden),
        "forbidden_hits": forbidden_hits,
        "overclaim_count": overclaims,
        "academic_leak_count": academic,
        "caption_len_ok": round(caption_ok, 3),
        "action_format_ok": round(action_ok, 3),
        "scene_order_match": scene_match,
        "risk_note_rate": round(risk_notes, 3),
        "avoid_expressions": len(script.avoid_expressions),
        "evidence_provided": provided,
        "evidence_cited": cited,
        "evidence_utilization": round(cited / provided, 3) if provided else None,
        "cited_papers": len(papers),
        "invalid_citations": result.invalid_citations,
        "scenes_with_citation": round(sum(1 for s in script.scenes if s.citations) / n, 3),
        "total_tokens": usage_total,
        "latency_sec": round(result.latency_sec, 2),
    }
