"""学习进度、掌握度与仪表盘相关的请求与响应模型。"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.goal import GoalOut
from app.schemas.path import PathSummaryOut


class MasteryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    knowledge_point: str
    score: float
    exercise_score: float
    coding_score: float
    task_score: float
    updated_at: datetime


class TodayTaskOut(BaseModel):
    unit_id: int
    path_id: int
    title: str
    stage_title: str
    knowledge_points: list[str]
    estimated_minutes: int
    status: str


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    payload: dict
    created_at: datetime


class StudyTimeCreate(BaseModel):
    minutes: int = Field(ge=1, le=600, description="本次学习时长（分钟）")
    note: str = Field(default="", max_length=200)


class DashboardOut(BaseModel):
    active_goal: GoalOut | None
    path: PathSummaryOut | None
    today_tasks: list[TodayTaskOut]
    today_completed: int
    week_completed_units: int
    week_study_minutes: int
    streak_days: int
    total_completed_units: int
    average_mastery: float
    mastery: list[MasteryOut]
    weak_knowledge_points: list[MasteryOut]
    wrong_question_count: int = 0
    due_review_count: int = 0
    recent_events: list[EventOut]


class TimerStartRequest(BaseModel):
    unit_id: int | None = Field(default=None, gt=0, description="关联的学习单元（可选）")


class TimerManualRequest(BaseModel):
    minutes: int = Field(ge=1, le=600, description="补录的学习时长（分钟）")
    unit_id: int | None = Field(default=None, gt=0, description="关联的学习单元（可选）")
    note: str = Field(default="", max_length=200)


class TimerFinishRequest(BaseModel):
    note: str = Field(default="", max_length=200)


class TimerOut(BaseModel):
    id: int
    unit_id: int | None = None
    unit_title: str = ""
    status: str
    source: str = "timer"
    started_at: datetime
    ended_at: datetime | None = None
    elapsed_seconds: int = 0
    duration_seconds: int = 0
    minutes: int = 0
    note: str = ""
    created_at: datetime


class TimerStateOut(BaseModel):
    active: TimerOut | None = None
    today_minutes: int = 0
    week_minutes: int = 0
    recent: list[TimerOut] = Field(default_factory=list)


class TimerFinishOut(BaseModel):
    timer: TimerOut
    minutes: int
    today_minutes: int
    week_minutes: int
    message: str = ""
