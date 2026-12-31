"""学习笔记（M9）请求、AI 草稿与响应模型。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

MAX_NOTE_WINDOW_DAYS = 365  # 0 表示全部时间


class NoteOptions(BaseModel):
    """笔记内容开关；答疑与收藏补充默认关闭。"""

    include_recent: bool = True
    include_wrong: bool = True
    include_weak: bool = True
    include_chat: bool = False
    include_favorites: bool = False


class NoteGenerateRequest(BaseModel):
    window_days: int = Field(
        default=7,
        ge=0,
        le=MAX_NOTE_WINDOW_DAYS,
        description="最近 N 天（1–365），0 表示全部时间",
    )
    options: NoteOptions = Field(default_factory=NoteOptions)
    refresh: bool = Field(default=False, description="同水位线时是否强制重新生成")


class NoteDraftExample(BaseModel):
    """单条代表性错题（题干、作答、解析均限长且已脱敏）。"""

    source: str = "exercise"  # exercise / coding
    question_id: int = 0
    submission_id: int | None = None
    type: str = ""
    stem: str = ""
    your_answer: str = ""
    correct_answer: str = ""
    explanation: str = ""
    hint: str = ""
    wrong_count: int = 1
    last_wrong_at: str = ""


class NoteDraftSection(BaseModel):
    """按知识点组织的笔记小节。"""

    knowledge_point: str
    category: str = "recent"  # high_freq / weak / recent
    score: float | None = None
    is_weak: bool = False
    error_count: int = 0
    wrong_question_count: int = 0
    units: list[str] = Field(default_factory=list)
    summary: str = ""
    review_item: str = ""
    pitfalls: list[str] = Field(default_factory=list)
    wrong_examples: list[NoteDraftExample] = Field(default_factory=list)


class StudyNoteDraft(BaseModel):
    """AI 生成的学习笔记 JSON 结构（Mock 与真实模型共用）。"""

    title: str = ""
    overview: str = ""
    sections: list[NoteDraftSection] = Field(default_factory=list)
    review_checklist: list[str] = Field(default_factory=list)
    highlights: list[str] = Field(default_factory=list)


class NoteOut(BaseModel):
    id: int
    window_days: int
    options: dict = Field(default_factory=dict)
    title: str
    markdown: str
    sections: list[dict] = Field(default_factory=list)
    stats: dict = Field(default_factory=dict)
    is_degraded: bool = False
    degraded_reason: str = ""
    model: str = "mock-tutor"
    prompt_version: str = "note-v1"
    is_reused: bool = False
    reused_from: dict | None = None
    created_at: datetime
    updated_at: datetime


class NoteListItem(BaseModel):
    id: int
    window_days: int
    title: str
    model: str = "mock-tutor"
    is_degraded: bool = False
    degraded_reason: str = ""
    stats: dict = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
