"""自适应推荐相关的响应模型：根据掌握度与进度给出下一步学习建议。"""
from typing import Literal

from pydantic import BaseModel, Field

AdaptiveLevel = Literal["weak", "new", "consolidating", "mastered"]
AdaptiveAction = Literal["remedial", "learn", "practice", "advance"]


class AdaptiveUnit(BaseModel):
    id: int
    title: str
    stage_title: str = ""
    status: str
    knowledge_points: list[str] = Field(default_factory=list)
    mastery: float = 0.0


class AdaptiveKnowledgePoint(BaseModel):
    name: str
    score: float = 0.0
    level: AdaptiveLevel = "new"
    action: AdaptiveAction = "learn"
    reason: str = ""
    suggested_exercise_count: int = 3
    suggested_difficulty: str = "easy"
    suggested_coding_difficulty: str = "easy"
    suggested_resource_difficulty: str = "beginner"
    in_path: bool = True


class SuggestedExercise(BaseModel):
    knowledge_point: str
    knowledge_points: list[str] = Field(default_factory=list)
    count: int = 3
    difficulty: str = "easy"
    reason: str = ""


class SuggestedCoding(BaseModel):
    unit_id: int | None = None
    unit_title: str = ""
    difficulty: str = "easy"
    count: int = 1
    reason: str = ""


class SuggestedResource(BaseModel):
    unit_id: int | None = None
    unit_title: str = ""
    difficulty: str = "beginner"
    note: str = ""


class AdaptiveNextStep(BaseModel):
    type: str
    title: str
    description: str
    route: str
    priority: int = 1


class AdaptivePlanOut(BaseModel):
    average_mastery: float = 0.0
    progress_percent: float = 0.0
    completed_units: int = 0
    total_units: int = 0
    weak_count: int = 0
    mastered_count: int = 0
    current_unit: AdaptiveUnit | None = None
    knowledge_points: list[AdaptiveKnowledgePoint] = Field(default_factory=list)
    suggested_exercise: SuggestedExercise
    suggested_coding: SuggestedCoding
    suggested_resource: SuggestedResource
    next_steps: list[AdaptiveNextStep] = Field(default_factory=list)
    summary: str = ""
