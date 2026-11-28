"""CreatorAgentState (1~7단계 전체 공유 TypedDict)."""

from __future__ import annotations

from typing import Any, Literal, Optional, TypedDict


class CreatorAgentState(TypedDict, total=False):
    """1~7단계 파이프라인 전체에서 공유하는 LangGraph 상태.

    주의: 팀 공통 계약이므로 키 이름이나 타입 변경 시 팀원 전체와 합의 후 수정합니다.
    """

    # 1~2단계 사용자 입력
    category: str
    video_format: Literal["shorts", "longform", "all"]
    benchmark_creator: Optional[str]
    user_topic: Optional[str]
    selected_trend: Optional[str]
    search_query: Optional[str]
    max_trends: int
    max_results: int

    # 1단계 사용자 입력부 Total Trend Agent 출력
    total_trend_brief: str
    total_trends: list[dict[str, Any]]  # list[TrendTopicItem.model_dump()]
    total_trend_is_mock: bool
    total_trend_message: Optional[str]

    # 2~3단계 YouTube Trend Agent 출력
    recommend_mode: Literal["trending", "creator"]
    recommended_videos: list[dict[str, Any]]  # list[VideoCandidate.model_dump()]
    trend_is_mock: bool
    recommend_search_query: Optional[str]
    recommend_message: Optional[str]

    # 3~4단계 Human-in-the-Loop 선택 영상
    selected_video: dict[str, Any]  # VideoCandidate.model_dump()

    # 5단계 Analysis Agent 출력
    analysis_report: dict[str, Any]  # AnalysisReport.model_dump()

    # 6단계 Script Agent 출력
    generated_script: dict[str, Any]  # GeneratedScript.model_dump()

    # 7단계 Risk Agent 출력
    risk_report: dict[str, Any]  # RiskReport.model_dump()

    # 실행 메타데이터
    current_step: str
    errors: list[str]
