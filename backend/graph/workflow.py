"""total_trend_graph(사용자 입력 트렌드) / discovery_graph(YouTube Trend) / analyze_graph(5->6->7) 컴파일."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from backend.agents.analysis.node import analysis_node
from backend.agents.risk.node import risk_node
from backend.agents.script.node import script_node
from backend.agents.total_trend.node import total_trend_node
from backend.agents.trend.node import youtube_trend_node
from backend.graph.state import CreatorAgentState


def build_total_trend_graph():
    """사용자 입력부: 카테고리/관심 주제 -> Total Trend Agent -> 최신 트렌드 주제 N개 추천."""
    graph = StateGraph(CreatorAgentState)
    graph.add_node("total_trend", total_trend_node)
    graph.add_edge(START, "total_trend")
    graph.add_edge("total_trend", END)
    return graph.compile()


def build_discovery_graph():
    """1~3단계: 사용자 입력 -> YouTube Trend Agent -> 추천 유튜브 영상 목록 그래프."""
    graph = StateGraph(CreatorAgentState)
    graph.add_node("youtube_trend", youtube_trend_node)
    graph.add_edge(START, "youtube_trend")
    graph.add_edge("youtube_trend", END)
    return graph.compile()


def build_analyze_graph():
    """4~7단계: 선택 영상 -> Analysis Agent(5) -> Script Agent(6) -> Risk Agent(7) 그래프."""
    graph = StateGraph(CreatorAgentState)
    graph.add_node("analysis", analysis_node)
    graph.add_node("script", script_node)
    graph.add_node("risk", risk_node)

    graph.add_edge(START, "analysis")
    graph.add_edge("analysis", "script")
    graph.add_edge("script", "risk")
    graph.add_edge("risk", END)
    return graph.compile()


total_trend_graph = build_total_trend_graph()
discovery_graph = build_discovery_graph()
youtube_trend_graph = discovery_graph
analyze_graph = build_analyze_graph()
