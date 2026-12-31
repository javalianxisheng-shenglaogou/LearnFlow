"""学习路径相关的请求与响应模型。"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

UnitStatus = Literal["not_started", "in_progress", "completed", "skipped"]


class PathGenerateRequest(BaseModel):
    goal_id: int | None = Field(default=None, description="不传则使用当前进行中的学习目标")


class UnitUpdate(BaseModel):
    status: UnitStatus


class UnitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    stage_id: int
    path_id: int
    order_no: int
    title: str
    objectives: list[str]
    knowledge_points: list[str]
    estimated_minutes: int
    status: str
    started_at: datetime | None
    completed_at: datetime | None


class StageOut(BaseModel):
    id: int
    path_id: int
    order_no: int
    title: str
    objective: str
    acceptance_criteria: str
    estimated_minutes: int
    units: list[UnitOut]


class PathSummaryOut(BaseModel):
    id: int
    goal_id: int
    goal_title: str
    version: int
    summary: str
    status: str
    source: str
    total_units: int
    completed_units: int
    skipped_units: int
    progress_percent: float
    total_minutes: int
    completed_minutes: int
    created_at: datetime
    updated_at: datetime


class PathDetailOut(PathSummaryOut):
    stages: list[StageOut]
    current_unit_id: int | None
