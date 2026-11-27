"""사용자 입력부 Total Trend Agent: 전반 트렌드 신호 수집 + 추천 트렌드 주제 생성.

[팀원 커스터마이징 가이드]
- 외부 트렌드 소스(네이버 데이터랩, Google Trends, 커뮤니티 등) 연동이나
  다단계 리서치 에이전트로 확장할 때 이 파일을 수정하세요.
- `run_total_trend_agent(...) -> TotalTrendResponse` 계약만 유지하면 프론트/백엔드와 그대로 호환됩니다.
"""

from __future__ import annotations

import json
from typing import Optional

from backend.agents.total_trend.prompts import (
    TOTAL_TREND_SYSTEM_PROMPT,
    TOTAL_TREND_USER_PROMPT_TEMPLATE,
)
from backend.graph.config import config
from backend.schemas.discovery import TotalTrendResponse, TrendTopicItem
from backend.tools.total_trend_tools import fetch_total_trend_signals_tool


def _build_mock_total_trends(
    category: str,
    user_topic: Optional[str],
    max_trends: int,
) -> TotalTrendResponse:
    """API 키 미설정 또는 외부 신호 수집 실패 시 즉시 동작하는 카테고리 맞춤 트렌드 fallback."""
    focus = (user_topic or category).strip()
    items = [
        TrendTopicItem(
            trend_id="TREND-01",
            keyword=f"{focus} 가성비 vs 프리미엄 블라인드 비교",
            category_fit=f"{category} 시청자가 가장 빠르게 클릭하는 가격 대비 성능 검증 포맷",
            summary="고물가 기조 속에서 비싼 제품과 저가 대안의 실제 체감 차이를 검증하는 콘텐츠가 높은 조회수를 기록 중입니다.",
            suggested_angle=f"가격을 숨기고 {focus} 2종을 먼저 비교한 뒤 마지막에 가격과 승자를 공개하는 3분 실험형 영상",
            source_signals=["YouTube 급상승", "비교실험 포맷"],
            heat_score=94,
        ),
        TrendTopicItem(
            trend_id="TREND-02",
            keyword=f"초보자가 {focus}에서 가장 많이 후회하는 실수 TOP 3",
            category_fit=f"{category} 입문자 유입과 저장·공유를 동시에 끌어내는 체크리스트 포맷",
            summary="성공담보다 '실패 피하기/돈 아끼기' 프레임이 숏폼과 미드폼 모두에서 높은 초반 완주율을 보이고 있습니다.",
            suggested_angle=f"실제 흔한 실패 사례를 초반 10초에 보여주고 바로 교정 방법을 제시하는 체크리스트 구성",
            source_signals=["검색 트렌드", "실수방지 포맷"],
            heat_score=89,
        ),
        TrendTopicItem(
            trend_id="TREND-03",
            keyword=f"요즘 {category} 판도 바뀐 신제품·AI 활용법",
            category_fit=f"{category} 핵심 타깃의 최신 변화 호기심을 자극하는 트렌드 브리핑 포맷",
            summary="신규 기능·신제품·AI 도구를 기존 방식과 1:1로 비교해 시간/비용 절감 효과를 보여주는 영상이 주목받고 있습니다.",
            suggested_angle=f"기존 방식 vs 최신 {focus} 방식을 60초 안에 타임랩스로 대비시키는 비포/애프터 기획",
            source_signals=["뉴스/검색 이슈", "YouTube 급상승"],
            heat_score=86,
        ),
        TrendTopicItem(
            trend_id="TREND-04",
            keyword=f"현실 {focus} 2주 실사용 솔직 장단점",
            category_fit=f"광고 피로도가 높은 {category} 분야에서 신뢰도를 확보하는 장기 사용기 포맷",
            summary="단순 개봉기보다 단점 1~2가지를 명확히 짚어주는 실사용 리뷰에 댓글 토론과 구독 전환이 집중되고 있습니다.",
            suggested_angle="장점 2개와 치명적 단점 1개를 표로 정리하고 추천 대상을 상황별로 나누어 제안",
            source_signals=["커뮤니티 반응", "내돈내산 리뷰"],
            heat_score=83,
        ),
        TrendTopicItem(
            trend_id="TREND-05",
            keyword=f"바쁜 직장인을 위한 {focus} 3분 핵심 요약",
            category_fit=f"{category} 정보 탐색 시간을 줄여주는 고밀도 요약 포맷",
            summary="긴 설명 대신 챕터 자막과 핵심 수치만 압축 전달하는 3~5분 미드폼이 알고리즘 추천에 유리합니다.",
            suggested_angle="초반 15초에 최종 결론 3줄을 먼저 띄우고 구간별로 근거만 빠르게 짚는 압축 가이드",
            source_signals=["숏폼/미드폼 포맷", "YouTube 급상승"],
            heat_score=80,
        ),
    ]
    return TotalTrendResponse(
        category=category,
        user_topic=user_topic,
        overall_trend_brief=(
            f"최근 '{category}' 분야에서는 가성비 검증, 실패 방지 체크리스트, "
            "초반 15초 결론 선공개형 실용 포맷이 높은 시청 지속 시간과 댓글 반응을 이끌고 있습니다."
        ),
        trends=items[: max(1, min(max_trends, len(items)))],
        is_mock=True,
    )


def run_total_trend_agent(
    category: str,
    benchmark_creator: Optional[str] = None,
    user_topic: Optional[str] = None,
    max_trends: int = 5,
) -> TotalTrendResponse:
    """사용자 입력부 Total Trend Agent 실행 진입점."""
    capped = max(1, min(max_trends, 8))
    signals = fetch_total_trend_signals_tool.invoke(
        {"category": category, "user_topic": user_topic}
    )

    if config.has_openai_key:
        try:
            from langchain_core.messages import HumanMessage, SystemMessage
            from langchain_openai import ChatOpenAI

            llm = ChatOpenAI(
                model=config.llm_model,
                api_key=config.openai_api_key,
                temperature=0.4,
                max_tokens=1100,
            ).with_structured_output(TotalTrendResponse)

            user_prompt = TOTAL_TREND_USER_PROMPT_TEMPLATE.format(
                category=category,
                benchmark_creator=benchmark_creator or "미지정",
                user_topic=user_topic or "미지정",
                max_trends=capped,
                signals_json=json.dumps(signals, ensure_ascii=False),
            )
            result = llm.invoke(
                [
                    SystemMessage(content=TOTAL_TREND_SYSTEM_PROMPT),
                    HumanMessage(content=user_prompt),
                ]
            )
            if isinstance(result, TotalTrendResponse) and result.trends:
                result.category = category
                result.user_topic = user_topic
                result.trends = result.trends[:capped]
                result.is_mock = False
                return result
        except Exception:
            pass

    return _build_mock_total_trends(category, user_topic, capped)
