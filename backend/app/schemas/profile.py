"""学习档案与首次引导相关的请求与响应模型。"""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.goal import GoalOut

Level = Literal["beginner", "intermediate", "advanced"]
LearningStyle = Literal["video", "text", "practice", "mixed"]
AnswerMode = Literal["guided", "direct"]
Avatar = Literal["", "sprout", "rocket", "book", "star", "bulb", "target", "compass", "pencil"]
ALLOWED_AVATARS: tuple[str, ...] = (
    "",
    "sprout",
    "rocket",
    "book",
    "star",
    "bulb",
    "target",
    "compass",
    "pencil",
)


def _clean_interests(values: list[str] | None) -> list[str] | None:
    if values is None:
        return None
    cleaned: list[str] = []
    for item in values:
        text = item.strip()
        if text and text not in cleaned:
            cleaned.append(text)
    return cleaned[:20]


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    display_name: str
    avatar: str = ""
    level: str
    interests: list[str]
    weekly_hours: float
    learning_style: str
    answer_mode: str
    onboarding_completed: bool
    updated_at: datetime


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=50)
    avatar: Avatar | None = None
    level: Level | None = None
    interests: list[str] | None = Field(default=None, max_length=20)
    weekly_hours: float | None = Field(default=None, ge=1, le=80)
    learning_style: LearningStyle | None = None
    answer_mode: AnswerMode | None = None

    @field_validator("interests")
    @classmethod
    def validate_interests(cls, value: list[str] | None) -> list[str] | None:
        return _clean_interests(value)


class OnboardingRequest(BaseModel):
    display_name: str = Field(default="", max_length=50)
    level: Level = "beginner"
    interests: list[str] = Field(default_factory=list, max_length=20)
    weekly_hours: float = Field(default=5, ge=1, le=80)
    learning_style: LearningStyle = "mixed"
    answer_mode: AnswerMode = "guided"

    goal_title: str = Field(min_length=2, max_length=120)
    goal_description: str = Field(default="", max_length=1000)
    target_date: date | None = None

    @field_validator("interests")
    @classmethod
    def validate_interests(cls, value: list[str]) -> list[str]:
        return _clean_interests(value) or []


class OnboardingResponse(BaseModel):
    profile: ProfileOut
    goal: GoalOut
