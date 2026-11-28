"""원본 분석 결과를 근거로 제목 후보만 생성합니다. 새 대본은 생성하지 않습니다."""

from __future__ import annotations

import random

from backend.graph.config import config
from backend.schemas.titles import TitleIdeasRequest, TitleIdeasResponse


def _fallback_titles(request: TitleIdeasRequest) -> TitleIdeasResponse:
    topic = request.user_topic.strip() or request.category.strip() or "이 주제"
    keyword = next((word for word in request.trend_keywords if word.strip()), request.category)
    hook = request.hook_type.strip() or "핵심 비교"
    candidates = [
        f"{topic}, 직접 확인해보니 달랐던 점 3가지",
        f"{topic} 살까 말까? {hook} 영상에서 확인한 기준",
        f"{keyword} 관심 있다면? 원본 영상의 핵심 장면 분석",
        f"{request.category} {topic} 분석｜시청자가 주목한 포인트",
        f"{topic} 비교할 때 놓치기 쉬운 기준, 영상으로 확인했습니다",
    ]
    random.shuffle(candidates)
    return TitleIdeasResponse(title_ideas=candidates[:3], is_mock=True)


def generate_title_ideas(request: TitleIdeasRequest) -> TitleIdeasResponse:
    """카테고리·세부 주제·원본 분석 근거를 반영해 제목 후보 3개를 생성합니다."""
    if not config.has_openai_key:
        return _fallback_titles(request)

    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI
        from backend.graph.config import build_chat_openai_kwargs

        model = ChatOpenAI(
            **build_chat_openai_kwargs(
                config.llm_model,
                api_key=config.openai_api_key,
                temperature=0.8,
                max_tokens=450,
            )
        ).with_structured_output(TitleIdeasResponse)
        result = model.invoke([
            SystemMessage(content=(
                "당신은 숏폼 영상 제목 편집자입니다. 카테고리와 주제, 제공된 분석 근거로 제목 후보를 정확히 3개 만드세요. "
                "조회수 보장이나 근거 없는 숫자·효과를 주장하지 말고, 원본 대본이나 영상 제목을 그대로 복사하지 마세요. "
                "서로 다른 각도(궁금증, 검색 의도, 비교/실용 정보)를 사용하고 한국어로 짧고 자연스럽게 작성하세요. 새 대본은 쓰지 마세요."
            )),
            HumanMessage(content=request.model_dump_json()),
        ])
        if isinstance(result, TitleIdeasResponse) and result.title_ideas:
            return TitleIdeasResponse(title_ideas=result.title_ideas[:3], is_mock=False)
    except Exception:
        pass

    return _fallback_titles(request)
