"""应用配置，统一从环境变量 / .env 读取。"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "智能学习伙伴"
    app_version: str = "1.0.2"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    database_url: str = "sqlite:///./learning_companion.db"
    secret_key: str = "dev-secret-change-me-please-use-a-32-byte-minimum-key"
    access_token_expire_minutes: int = 60 * 24 * 7
    jwt_algorithm: str = "HS256"
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # AI 模型（OpenAI 兼容）
    ai_provider: str = "mock"
    ai_base_url: str = "https://api.deepseek.com"
    ai_api_key: str = ""
    ai_model: str = "deepseek-chat"

    # 联网搜索
    search_provider: str = "mock"
    search_api_key: str = ""
    search_cache_ttl_hours: int = 24
    search_timeout_seconds: int = 8

    # 答疑对话
    chat_history_limit: int = 10

    # 学习笔记生成（同步硬超时，低于常见网关 30s/60s）
    note_ai_timeout_seconds: float = 8.0

    # 本地代码执行器
    sandbox_timeout_seconds: int = 5
    sandbox_max_output_bytes: int = 65536
    sandbox_max_concurrency: int = 2


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
