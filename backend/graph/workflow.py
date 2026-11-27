"""discovery_graph(1~3번) / analyze_graph(5 -> 6 -> 7번) 컴파일."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from backend.agents.analysis.node import analysis_node
from backend.agents.risk.node import risk_node
from backend.agents.script.node import script_node
from backend.agents.trend.node import trend_node
from backend.graph.state import CreatorAgentState


def build_discovery_graph():
    """1~3단계: 사용자 입력 -> Trend Agent -> 추천 영상 목록 그래프."""
    graph = StateGraph(CreatorAgentState)
    graph.add_node("trend", trend_node)
    graph.add_edge(START, "trend")
    graph.add_edge("trend", END)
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


discovery_graph = build_discovery_graph()
analyze_graph = build_analyze_graph()
