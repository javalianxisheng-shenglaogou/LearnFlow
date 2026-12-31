"""练习题、作答判分与错题本相关的请求与响应模型。"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ExerciseType = Literal["single", "multiple", "judgment", "fill", "short_answer"]
Difficulty = Literal["easy", "medium", "hard"]
DifficultyOption = Literal["easy", "medium", "hard", "mixed"]


class OptionOut(BaseModel):
    key: str
    text: str


class ExerciseGenerateRequest(BaseModel):
    unit_id: int | None = Field(default=None, description="按学习单元出题")
    knowledge_point: str | None = Field(default=None, max_length=100, description="按单个知识点出题")
    knowledge_points: list[str] = Field(
        default_factory=list, max_length=5, description="按多个知识点出题（优先于 knowledge_point）"
    )
    types: list[ExerciseType] = Field(default_factory=list, max_length=5, description="题型，空则全部")
    difficulty: DifficultyOption = "mixed"
    count: int = Field(default=5, ge=1, le=10)
    reuse: bool = Field(default=True, description="优先复用该知识点下尚未作答的题目")
    adaptive: bool = Field(
        default=False,
        description="自适应模式：未显式指定时，按掌握度自动选择知识点、题量与难度",
    )


class ExerciseOut(BaseModel):
    """作答前展示的题目信息（不包含答案与解析）。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    unit_id: int | None
    type: str
    stem: str
    options: list[OptionOut] = Field(default_factory=list)
    difficulty: str
    knowledge_points: list[str] = Field(default_factory=list)
    source: str
    created_at: datetime


class ExerciseSubmit(BaseModel):
    answer: str = Field(min_length=1, max_length=4000)


class AttemptFeedback(BaseModel):
    summary: str = ""
    matched_points: list[dict] = Field(default_factory=list)
    missing_points: list[dict] = Field(default_factory=list)
    suggestion: str = ""


class MasteryBrief(BaseModel):
    knowledge_point: str
    score: float
    exercise_score: float
    task_score: float


class WrongQuestionOut(BaseModel):
    id: int
    exercise: ExerciseOut
    review_count: int
    wrong_count: int
    mastered: bool
    next_review_at: datetime | None
    last_wrong_at: datetime
    due: bool
    created_at: datetime


class AttemptResultOut(BaseModel):
    attempt_id: int
    exercise_id: int
    is_correct: bool
    score: float
    correct_answer: str
    explanation: str
    feedback: AttemptFeedback
    knowledge_points: list[str]
    mastery: list[MasteryBrief] = Field(default_factory=list)
    wrong_question: WrongQuestionOut | None = None


class AttemptAppeal(BaseModel):
    reason: str = Field(default="", max_length=255)


class AttemptAppealOut(BaseModel):
    attempt_id: int
    appealed: bool
    appeal_reason: str


class WrongQuestionUpdate(BaseModel):
    mastered: bool


class ExerciseMetaKnowledgePoint(BaseModel):
    name: str
    score: float = 0.0
    exercise_score: float = 0.0
    task_score: float = 0.0
    weak: bool = False
    in_path: bool = False


class ExerciseMetaUnit(BaseModel):
    id: int
    title: str
    status: str
    knowledge_points: list[str] = Field(default_factory=list)


class ExerciseMetaOut(BaseModel):
    knowledge_points: list[ExerciseMetaKnowledgePoint]
    units: list[ExerciseMetaUnit]
    current_unit: ExerciseMetaUnit | None
    total_exercises: int
    total_attempts: int
    correct_attempts: int
    accuracy: float
    wrong_count: int
    due_count: int
