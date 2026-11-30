"""사용자 입력부 Total Trend Agent: 입력 가드레일 + 전반 트렌드 신호 수집 + 짧은 YouTube 검색어(search_query) 포함 추천.

[팀원 커스터마이징 가이드]
- 외부 트렌드 소스(네이버 데이터랩, Google Trends, 커뮤니티 등) 연동이나
  다단계 리서치 에이전트로 확장할 때 이 파일을 수정하세요.
- `run_total_trend_agent(...) -> TotalTrendResponse` 계약만 유지하면 프론트/백엔드와 그대로 호환됩니다.
"""

from __future__ import annotations

import json
import re
from typing import Optional

from pydantic import BaseModel, Field

from backend.agents.total_trend.prompts import (
    TOTAL_TREND_SYSTEM_PROMPT,
    TOTAL_TREND_USER_PROMPT_TEMPLATE,
)
from backend.graph.config import config
from backend.schemas.discovery import TotalTrendResponse, TrendEvidence, TrendTopicItem
from backend.services.youtube_api import build_clean_youtube_query
from backend.tools.total_trend_tools import fetch_total_trend_signals_tool


class _LLMTrendItem(BaseModel):
    trend_id: str
    keyword: str
    search_query: str = ""
    category_fit: str = ""
    summary: str
    suggested_angle: str
    source_signals: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    heat_score: int = Field(default=80, ge=1, le=100)


class _LLMTotalTrendOutput(BaseModel):
    overall_trend_brief: str
    trends: list[_LLMTrendItem] = Field(default_factory=list)

_JAMO_ONLY_RE = re.compile(r"^[ㄱ-ㅎㅏ-ㅣ\s]+$")
_REPEAT_CHAR_RE = re.compile(r"^(.)\1{2,}$")
_MEANINGFUL_CHAR_RE = re.compile(r"[가-힣A-Za-z]")


def validate_content_input(
    category: str,
    user_topic: Optional[str] = None,
    benchmark_creator: Optional[str] = None,
    require_category: bool = True,
) -> Optional[str]:
    """의미 없는 자모 나열/난수/기호 입력을 사전 차단해 할루시네이션을 방지합니다."""
    for label, value, required in [
        ("콘텐츠 카테고리", category, require_category),
        ("내 콘텐츠 주제", user_topic, False),
        ("벤치마킹 크리에이터", benchmark_creator, False),
    ]:
        if not value or not value.strip():
            if required:
                return f"{label}를 입력해 주세요."
            continue
        cleaned = value.strip()
        if _JAMO_ONLY_RE.match(cleaned):
            return f"{label}에 자음/모음만 나열된 값('{cleaned}')이 입력되었습니다. 구체적인 단어를 입력해 주세요."
        compact = re.sub(r"\s+", "", cleaned)
        if _REPEAT_CHAR_RE.match(compact):
            return f"{label}에 의미 없는 반복 문자열('{cleaned}')이 입력되었습니다. 구체적인 주제를 입력해 주세요."
        if not _MEANINGFUL_CHAR_RE.search(cleaned):
            return f"{label}에 유효한 한글/영문 키워드가 없습니다. 구체적인 주제를 입력해 주세요."
    return None


def _build_mock_total_trends(
    category: str,
    user_topic: Optional[str],
    max_trends: int,
) -> TotalTrendResponse:
    """API 키 미설정 또는 외부 신호 수집 실패 시 즉시 동작하는 카테고리 맞춤 트렌드 fallback."""
    focus = (user_topic or category).strip()
    clean_focus = build_clean_youtube_query(category, user_topic, max_tokens=2)
    items = [
        TrendTopicItem(
            trend_id="TREND-01",
            keyword=f"{focus} 가성비 vs 프리미엄 블라인드 비교",
            search_query=f"{clean_focus} 가성비 비교",
            category_fit=f"{category} 시청자가 가장 빠르게 클릭하는 가격 대비 성능 검증 포맷",
            summary="고물가 기조 속에서 비싼 제품과 저가 대안의 실제 체감 차이를 검증하는 콘텐츠가 높은 조회수를 기록 중입니다.",
            suggested_angle=f"가격을 숨기고 {focus} 2종을 먼저 비교한 뒤 마지막에 가격과 승자를 공개하는 실험형 영상",
            source_signals=["YouTube 급상승", "비교실험 포맷"],
            heat_score=94,
        ),
        TrendTopicItem(
            trend_id="TREND-02",
            keyword=f"{focus} 입문자 필수 실수 방지 체크리스트",
            search_query=f"{clean_focus} 입문 추천",
            category_fit=f"{category} 입문자 유입과 저장·공유를 동시에 끌어내는 체크리스트 포맷",
            summary="성공담보다 '실패 피하기/돈 아끼기' 프레임이 숏폼과 미드폼 모두에서 높은 초반 완주율을 보이고 있습니다.",
            suggested_angle=f"실제 흔한 실패 사례를 초반 10초에 보여주고 바로 교정 방법을 제시하는 체크리스트 구성",
            source_signals=["검색 트렌드", "실수방지 포맷"],
            heat_score=89,
        ),
        TrendTopicItem(
            trend_id="TREND-03",
            keyword=f"요즘 {category} 신제품·신기능 실전 활용",
            search_query=f"{clean_focus} 신제품 리뷰",
            category_fit=f"{category} 핵심 타깃의 최신 변화 호기심을 자극하는 트렌드 브리핑 포맷",
            summary="신규 기능·신제품을 기존 방식과 1:1로 비교해 시간/비용 절감 효과를 보여주는 영상이 주목받고 있습니다.",
            suggested_angle=f"기존 방식 vs 최신 {focus} 방식을 빠르게 대비시키는 비포/애프터 기획",
            source_signals=["뉴스/검색 이슈", "YouTube 급상승"],
            heat_score=86,
        ),
        TrendTopicItem(
            trend_id="TREND-04",
            keyword=f"{focus} 장기 실사용 솔직 장단점 리뷰",
            search_query=f"{clean_focus} 솔직 후기",
            category_fit=f"광고 피로도가 높은 {category} 분야에서 신뢰도를 확보하는 장기 사용기 포맷",
            summary="단순 개봉기보다 단점 1~2가지를 명확히 짚어주는 실사용 리뷰에 댓글 토론과 구독 전환이 집중되고 있습니다.",
            suggested_angle="장점 2개와 치명적 단점 1개를 표로 정리하고 추천 대상을 상황별로 나누어 제안",
            source_signals=["커뮤니티 반응", "내돈내산 리뷰"],
            heat_score=83,
        ),
        TrendTopicItem(
            trend_id="TREND-05",
            keyword=f"{focus} 핵심 3분 압축 가이드",
            search_query=f"{clean_focus} 꿀팁 정리",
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
    video_format: str = "all",
) -> TotalTrendResponse:
    """사용자 입력부 Total Trend Agent 실행 진입점."""
    invalid_msg = validate_content_input(category, user_topic, benchmark_creator)
    if invalid_msg:
        return TotalTrendResponse(
            category=category,
            user_topic=user_topic,
            overall_trend_brief="",
            trends=[],
            is_mock=False,
            message=invalid_msg,
        )

    capped = max(1, min(max_trends, 8))
    signals = fetch_total_trend_signals_tool.invoke(
        {"category": category, "user_topic": user_topic}
    )

    if config.has_openai_key:
        try:
            from langchain_core.messages import HumanMessage, SystemMessage
            from langchain_openai import ChatOpenAI
            from backend.graph.config import build_chat_openai_kwargs

            llm = ChatOpenAI(
                **build_chat_openai_kwargs(
                    config.llm_model,
                    api_key=config.openai_api_key,
                    temperature=0.3,
                    max_tokens=1300,
                )
            ).with_structured_output(_LLMTotalTrendOutput)

            signal_list = signals.get("signals", []) if signals.get("ok") else []
            signal_map = {s["signal_id"]: s for s in signal_list if "signal_id" in s}

            # 토큰 절감을 위해 URL은 제외하고 signal_id·출처·제목·지표만 LLM에 전달 (URL은 Python에서 정확 매핑)
            compact_signals = [
                {
                    "signal_id": s["signal_id"],
                    "source_type": s["source_type"],
                    "title": s["title"],
                    "metric": s.get("metric"),
                }
                for s in signal_list
            ]
            format_hint = (
                "세로형 숏츠 (YouTube Shorts · 15초~최대 3분 이내, 빠른 초반 훅 기획 우선)"
                if video_format == "shorts"
                else ("가로형 롱폼 (일반 가로 영상 · 심층 비교·스토리텔링 기획 우선)" if video_format == "longform" else "전체 (숏츠/롱폼 무관)")
            )
            user_prompt = TOTAL_TREND_USER_PROMPT_TEMPLATE.format(
                category=f"{category} [목표 포맷: {format_hint}]",
                benchmark_creator=benchmark_creator or "미지정",
                user_topic=user_topic or "미지정",
                max_trends=capped,
                signals_json=json.dumps(
                    {
                        "counts": signals.get("counts", {}),
                        "signals": compact_signals,
                    },
                    ensure_ascii=False,
                ),
            )
            llm_out = llm.invoke(
                [
                    SystemMessage(content=TOTAL_TREND_SYSTEM_PROMPT),
                    HumanMessage(content=user_prompt),
                ]
            )
            if isinstance(llm_out, _LLMTotalTrendOutput) and llm_out.trends:
                resolved_items: list[TrendTopicItem] = []
                for idx, item in enumerate(llm_out.trends[:capped], start=1):
                    evidences: list[TrendEvidence] = []
                    for sid in item.evidence_ids[:3]:
                        raw_sig = signal_map.get(sid)
                        if not raw_sig:
                            continue
                        evidences.append(
                            TrendEvidence(
                                source_type=raw_sig["source_type"],
                                title=raw_sig["title"],
                                url=raw_sig.get("url"),
                                metric=raw_sig.get("metric"),
                            )
                        )
                    # LLM이 유효 signal_id를 놓친 경우에도 실수집 신호 1건 연결
                    if not evidences and signal_list:
                        fallback_sig = signal_list[(idx - 1) % len(signal_list)]
                        evidences.append(
                            TrendEvidence(
                                source_type=fallback_sig["source_type"],
                                title=fallback_sig["title"],
                                url=fallback_sig.get("url"),
                                metric=fallback_sig.get("metric"),
                            )
                        )

                    clean_sq = item.search_query.strip()
                    if not clean_sq or len(clean_sq.split()) > 5:
                        clean_sq = build_clean_youtube_query(
                            category,
                            clean_sq or item.keyword,
                            max_tokens=3,
                        )
                    cat_lower = (category or "").lower()
                    if any(tok in cat_lower for tok in ("남성", "남자")) and not any(
                        tok in clean_sq for tok in ("남자", "남성", "남친", "옴므", "맨즈")
                    ):
                        clean_sq = f"남자 {clean_sq}".strip()
                    elif any(tok in cat_lower for tok in ("여성", "여자")) and not any(
                        tok in clean_sq for tok in ("여자", "여성", "여친")
                    ):
                        clean_sq = f"여자 {clean_sq}".strip()

                    resolved_items.append(
                        TrendTopicItem(
                            trend_id=item.trend_id or f"TREND-{idx:02d}",
                            keyword=item.keyword,
                            search_query=clean_sq,
                            category_fit=item.category_fit,
                            summary=item.summary,
                            suggested_angle=item.suggested_angle,
                            source_signals=item.source_signals,
                            evidences=evidences,
                            heat_score=item.heat_score,
                        )
                    )
                return TotalTrendResponse(
                    category=category,
                    user_topic=user_topic,
                    overall_trend_brief=llm_out.overall_trend_brief,
                    trends=resolved_items,
                    is_mock=False,
                    message=None,
                )
        except Exception:
            pass

    return _build_mock_total_trends(category, user_topic, capped)
