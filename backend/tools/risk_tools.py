"""search_controversy_tool (밈·사건·법규 확인용 검색 툴, Risk Agent 선택 사용)."""

from __future__ import annotations

from typing import Any

from langchain_core.tools import tool

from backend.agents.risk.checklist import find_matching_guidelines


@tool
def search_controversy_tool(query: str) -> dict[str, Any]:
    """표현·밈·브랜드·법규 키워드에 대한 국내 크리에이터 리스크 가이드라인을 조회합니다."""
    try:
        cleaned = (query or "").strip()
        if not cleaned:
            return {
                "ok": False,
                "error": "검색어가 비어 있습니다.",
                "hint": "검토할 키워드(예: 협찬, 뒷광고, BGM, 모자이크, 효능 과장 등)를 입력하세요.",
            }

        matches = find_matching_guidelines(cleaned)
        return {
            "ok": True,
            "query": cleaned,
            "matched_count": len(matches),
            "guidelines": matches,
            "note": (
                "내장된 국내 크리에이터 리스크 체크리스트 기반 조회 결과입니다. "
                "최신 사건/법령은 업로드 전 공식 가이드라인을 최종 확인하세요."
            ),
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": f"리스크 가이드라인 조회 중 오류: {exc}",
            "hint": "내장 체크리스트 기준으로 검수를 계속 진행하세요.",
        }
