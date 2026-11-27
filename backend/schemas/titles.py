"""분석 근거 기반 제목 후보 요청·응답 스키마."""

from pydantic import BaseModel, Field


class TitleIdeasRequest(BaseModel):
    category: str
    user_topic: str = ""
    trend_keywords: list[str] = Field(default_factory=list)
    hook_type: str = ""
    hook_summary: str = ""
    success_factors: list[str] = Field(default_factory=list)
    trend_relations: list[str] = Field(default_factory=list)


class TitleIdeasResponse(BaseModel):
    title_ideas: list[str] = Field(default_factory=list)
    is_mock: bool = False
