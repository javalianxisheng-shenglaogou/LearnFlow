"""AI 适配层统一接口：Provider、消息结构与错误类型。"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field


class AIError(RuntimeError):
    """模型调用失败。"""


@dataclass
class ChatMessage:
    role: str
    content: str


@dataclass
class ChatRequest:
    """一次模型调用的输入。messages 已包含 system + 历史 + 当前问题。"""

    messages: list[ChatMessage]
    scene: str = "chat"
    answer_mode: str = "guided"
    stream: bool = True
    context: dict = field(default_factory=dict)
    citations: list[dict] = field(default_factory=list)
    model: str = ""


class AIProvider(ABC):
    """模型服务商统一接口：统一对话、流式输出，后续可扩展结构化输出。"""

    name: str = "base"
    model: str = ""

    @abstractmethod
    def stream(self, request: ChatRequest) -> Iterator[str]:
        """流式返回回答片段（delta 文本）。"""
        raise NotImplementedError

    def complete(self, request: ChatRequest) -> str:
        return "".join(self.stream(request))


def estimate_tokens(text: str) -> int:
    """粗略估算 token 数（中文约 2 字符/token，英文约 4 字符/token，统一按 2 字符估算）。"""
    if not text:
        return 0
    return max(1, len(text) // 2)
