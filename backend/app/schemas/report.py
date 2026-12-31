"""学习周报 / 阶段报告相关的请求与响应模型。"""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

PeriodType = Literal["weekly", "stage"]


class ReportGenerateRequest(BaseModel):
    period_type: PeriodType = "weekly"
    refresh: bool = Field(default=False, description="已有当期报告时是否重新生成")


class ReportSuggestion(BaseModel):
    title: str
    detail: str = ""


class ReportDraft(BaseModel):
    """AI 生成的学习报告 JSON 结构（Mock 与真实模型共用）。"""

    title: str
    summary: str
    highlights: list[str] = Field(default_factory=list)
    suggestions: list[ReportSuggestion] = Field(default_factory=list)


class ReportOut(BaseModel):
    id: int
    period_type: str
    period_start: date
    period_end: date
    title: str
    summary: str
    highlights: list[str] = Field(default_factory=list)
    suggestions: list[ReportSuggestion] = Field(default_factory=list)
    stats: dict = Field(default_factory=dict)
    model: str = "mock-tutor"
    created_at: datetime
    updated_at: datetime


class ReportListItem(BaseModel):
    id: int
    period_type: str
    period_start: date
    period_end: date
    title: str
    model: str = "mock-tutor"
    created_at: datetime
