"""대본 요청(한국어) → 논문 검색 쿼리(영어) 생성.

- naive_query: 번역·라우팅 없이 한국어 요청을 그대로 이어 붙인 단일 쿼리 (C. Naive RAG)
- build_routed_queries: LLM으로 영어 학술 검색어를 만들고 strategy/risk로 나눔 (D. Hybrid RAG)
"""

from __future__ import annotations

import logging

from pydantic import BaseModel, Field

from backend.graph.config import config
from backend.rag.settings import rerank_model
from backend.schemas.shooting_script import ShootingScriptRequest

logger = logging.getLogger(__name__)

# LLM 실패 시 사용할 기본 영어 쿼리
_FALLBACK_STRATEGY = [
    "factors that increase YouTube viewer engagement likes comments and view duration",
    "parasocial interaction between YouTubers and viewers and its effect on trust",
    "narrative transportation storytelling in short videos",
    "creator directly addressing the audience breaking the fourth wall",
]
_FALLBACK_RISK = [
    "moral outrage expression amplified by social feedback online",
    "why people participate in online firestorms against brands or creators",
    "polarization and hostile comments on YouTube videos",
]


class RoutedQueries(BaseModel):
    strategy_queries: list[str] = Field(..., description="English queries about engagement/storytelling/creator strategy (3-5)")
    risk_queries: list[str] = Field(..., description="English queries about backlash, outrage, firestorm, polarization risks (2-4)")


def naive_query(request: ShootingScriptRequest) -> str:
    parts = [request.category, request.user_topic or "", request.hook_type, request.hook_summary]
    parts += [s.original_analysis for s in request.scenes[:4]]
    if request.risk_report:
        parts += [request.risk_report.summary] + [i.title for i in request.risk_report.risk_items[:3]]
    return " ".join(p for p in parts if p)[:2000]


def build_routed_queries(request: ShootingScriptRequest) -> RoutedQueries:
    if not config.has_openai_key:
        return RoutedQueries(strategy_queries=_FALLBACK_STRATEGY, risk_queries=_FALLBACK_RISK)

    scenes = "\n".join(f"- {s.section_title}: {s.original_analysis[:160]}" for s in request.scenes)
    risks = (
        "\n".join(f"- [{i.category}/{i.severity}] {i.title}: {i.description[:160]}" for i in request.risk_report.risk_items)
        if request.risk_report
        else "- (none reported)"
    )
    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI

        llm = ChatOpenAI(model=rerank_model(), api_key=config.openai_api_key, temperature=0, timeout=60).with_structured_output(RoutedQueries)
        result = llm.invoke(
            [
                SystemMessage(
                    content=(
                        "Convert a Korean YouTube script-planning brief into English search queries for an academic corpus "
                        "(papers on YouTube engagement, parasocial interaction, narrative transportation, moral outrage, "
                        "online firestorms, comment polarization). Use research vocabulary, not Korean words. "
                        "strategy_queries: what makes the hook, delivery and storytelling engaging. "
                        "risk_queries: how the reported risks could trigger backlash/outrage/firestorm and how to avoid it."
                    )
                ),
                HumanMessage(
                    content=(
                        f"Category: {request.category}\nTopic: {request.user_topic or '-'}\n"
                        f"Hook: {request.hook_type} — {request.hook_summary}\nScenes:\n{scenes}\nRisks:\n{risks}"
                    )
                ),
            ]
        )
        if result.strategy_queries and result.risk_queries:
            return RoutedQueries(strategy_queries=result.strategy_queries[:5], risk_queries=result.risk_queries[:4])
    except Exception as exc:  # noqa: BLE001
        logger.warning("RAG 쿼리 생성 실패, 기본 쿼리 사용: %s", exc)
    return RoutedQueries(strategy_queries=_FALLBACK_STRATEGY, risk_queries=_FALLBACK_RISK)
