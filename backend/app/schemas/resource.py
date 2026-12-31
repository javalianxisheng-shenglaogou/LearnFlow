"""学习资源推荐相关的请求与响应模型。"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ResourceSource = Literal["curated", "search", "ai"]
ResourceFeedback = Literal["useful", "useless", "too_hard", "too_easy", ""]

ALLOWED_SOURCES: tuple[str, ...] = ("curated", "search", "ai")
ALLOWED_FEEDBACKS: tuple[str, ...] = ("useful", "useless", "too_hard", "too_easy")


class ResourceUnitOut(BaseModel):
    id: int
    title: str
    status: str
    stage_title: str
    knowledge_points: list[str] = Field(default_factory=list)
    estimated_minutes: int = 30


class ResourceItemOut(BaseModel):
    recommendation_id: int
    resource_id: int
    title: str
    url: str
    source_type: str
    summary: str
    difficulty: str
    duration_minutes: int
    tags: list[str] = Field(default_factory=list)
    reason: str
    score: float
    feedback: str
    ai_generated: bool
    favorited: bool = False
    created_at: datetime


class UnitResourcesOut(BaseModel):
    unit: ResourceUnitOut
    items: list[ResourceItemOut] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    search_used: bool = False
    search_cached: bool = False
    search_error: str | None = None
    ai_used: bool = False
    ai_error: str | None = None
    total: int = 0
    adaptive_difficulty: str = ""
    adaptive_note: str = ""


class ResourceFeedbackIn(BaseModel):
    recommendation_id: int = Field(gt=0)
    feedback: ResourceFeedback = ""


class ResourceFeedbackOut(BaseModel):
    recommendation_id: int
    resource_id: int
    feedback: str
    updated_at: datetime


class ResourceMetaUnit(BaseModel):
    id: int
    title: str
    status: str
    stage_title: str
    knowledge_points: list[str] = Field(default_factory=list)


class ResourceMetaOut(BaseModel):
    units: list[ResourceMetaUnit] = Field(default_factory=list)
    current_unit: ResourceMetaUnit | None = None
    total_recommendations: int = 0
    rated_count: int = 0
    useful_count: int = 0
    favorite_count: int = 0
    source_counts: dict[str, int] = Field(default_factory=dict)


class ResourceFavoriteIn(BaseModel):
    """收藏 / 更新收藏：标签与备注。"""

    tags: list[str] = Field(default_factory=list, max_length=10)
    note: str = Field(default="", max_length=200)

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            text = item.strip()[:20]
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned[:10]


class ResourceFavoriteOut(BaseModel):
    resource_id: int
    title: str
    url: str
    source_type: str
    summary: str
    difficulty: str
    duration_minutes: int
    resource_tags: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    note: str = ""
    ai_generated: bool = False
    created_at: datetime
    updated_at: datetime


class ResourceFavoriteListOut(BaseModel):
    items: list[ResourceFavoriteOut] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    total: int = 0
