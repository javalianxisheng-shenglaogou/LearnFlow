"""AI 适配层：统一 Provider 接口、提示词与本地 Mock 导师。"""
from app.ai.base import AIError, AIProvider, ChatMessage, ChatRequest, estimate_tokens
from app.ai.mock import MockTutorProvider
from app.ai.prompts import (
    EXPLAIN_PROMPT_VERSION,
    NOTE_PROMPT_VERSION,
    PROMPT_VERSION,
    REPORT_PROMPT_VERSION,
    REVIEW_PROMPT_VERSION,
    build_chat_messages,
    build_explain_messages,
    build_note_messages,
    build_report_messages,
    build_review_messages,
    build_system_prompt,
)
from app.core.config import settings


def get_ai_provider() -> AIProvider:
    """按配置选择模型 Provider；未配置密钥或 mock 模式使用本地 Mock 导师。"""
    provider_name = (settings.ai_provider or "mock").strip().lower()
    if provider_name == "openai" and settings.ai_api_key:
        from app.ai.openai_compat import OpenAICompatibleProvider

        return OpenAICompatibleProvider()
    return MockTutorProvider()


__all__ = [
    "AIError",
    "AIProvider",
    "ChatMessage",
    "ChatRequest",
    "EXPLAIN_PROMPT_VERSION",
    "estimate_tokens",
    "MockTutorProvider",
    "NOTE_PROMPT_VERSION",
    "PROMPT_VERSION",
    "REPORT_PROMPT_VERSION",
    "REVIEW_PROMPT_VERSION",
    "build_chat_messages",
    "build_explain_messages",
    "build_note_messages",
    "build_report_messages",
    "build_review_messages",
    "build_system_prompt",
    "get_ai_provider",
]
