"""OpenAI 兼容模型 Provider（DeepSeek / 通义千问 / Kimi / OpenAI 等）。

默认 AI_PROVIDER=mock，不调用本 Provider；配置 AI_PROVIDER=openai 且填写
AI_API_KEY 后启用。真实模型的深度接入（重试、结构化输出、用量统计）在后续
AI 专项中完善，这里保留与 Mock 一致的标准流式接口。
"""
from __future__ import annotations

import json
from collections.abc import Iterator

import httpx

from app.ai.base import AIError, AIProvider, ChatRequest
from app.core.config import settings


class OpenAICompatibleProvider(AIProvider):
    name = "openai_compat"

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.base_url = (base_url or settings.ai_base_url).rstrip("/")
        self.api_key = api_key if api_key is not None else settings.ai_api_key
        self.model = model or settings.ai_model
        self.timeout = timeout

    def stream(self, request: ChatRequest) -> Iterator[str]:
        if not self.api_key:
            raise AIError("未配置 AI_API_KEY，无法调用真实模型")

        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": request.model or self.model,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "stream": True,
            "temperature": 0.4,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            with httpx.stream(
                "POST", url, headers=headers, json=payload, timeout=self.timeout
            ) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line:
                        continue
                    text = line.strip()
                    if not text.startswith("data:"):
                        continue
                    data = text[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    content = delta.get("content")
                    if content:
                        yield content
        except httpx.HTTPError as exc:
            raise AIError(f"AI 服务请求失败：{exc}") from exc
