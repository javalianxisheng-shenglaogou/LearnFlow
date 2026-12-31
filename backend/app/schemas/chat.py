"""答疑会话、消息与联网搜索相关的请求与响应模型。"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AnswerMode = Literal["guided", "direct"]


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    context_unit_id: int | None = None


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    use_search: bool = False
    answer_mode: AnswerMode | None = None


class RegenerateRequest(BaseModel):
    use_search: bool = False
    answer_mode: AnswerMode | None = None


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    citations: list[dict] = Field(default_factory=list)
    model: str | None = None
    token_usage: dict = Field(default_factory=dict)
    suggestions: list[str] = Field(default_factory=list)
    created_at: datetime


class ConversationOut(BaseModel):
    id: int
    title: str
    context_unit_id: int | None
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class ConversationDetailOut(ConversationOut):
    messages: list[MessageOut] = Field(default_factory=list)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=200)
    top_k: int = Field(default=5, ge=1, le=10)


class SearchResultOut(BaseModel):
    index: int
    title: str
    url: str
    snippet: str
    source: str = ""
    published_at: str | None = None


class SearchResponse(BaseModel):
    query: str
    provider: str
    cached: bool
    results: list[SearchResultOut]
    error: str | None = None
