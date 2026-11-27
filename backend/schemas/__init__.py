"""공통 Pydantic 스키마 패키지 내보내기."""

from backend.schemas.analysis import (
    AnalysisReport,
    AnalyzeRequest,
    HookAnalysis,
    KeyframeMeta,
    PotentialRiskHint,
    SectionBreakdown,
)
from backend.schemas.discovery import (
    RecommendRequest,
    RecommendResponse,
    TotalTrendRequest,
    TotalTrendResponse,
    TrendTopicItem,
    VideoCandidate,
)
from backend.schemas.risk import (
    Mitigation,
    RiskItem,
    RiskReport,
    SimulatedComment,
)
from backend.schemas.script import GeneratedScript, ScriptSection

__all__ = [
    "TotalTrendRequest",
    "TrendTopicItem",
    "TotalTrendResponse",
    "RecommendRequest",
    "VideoCandidate",
    "RecommendResponse",
    "KeyframeMeta",
    "HookAnalysis",
    "SectionBreakdown",
    "PotentialRiskHint",
    "AnalysisReport",
    "AnalyzeRequest",
    "ScriptSection",
    "GeneratedScript",
    "RiskItem",
    "SimulatedComment",
    "Mitigation",
    "RiskReport",
]
