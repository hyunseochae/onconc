"""YouTube Trend Agent (기존 backend/agents/trend/ 유지 + youtube_trend 별칭 제공)."""

from backend.agents.trend.agent import run_trend_agent, run_youtube_trend_agent
from backend.agents.trend.node import trend_node, youtube_trend_node

__all__ = [
    "run_trend_agent",
    "run_youtube_trend_agent",
    "trend_node",
    "youtube_trend_node",
]
