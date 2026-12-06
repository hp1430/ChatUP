from __future__ import annotations

import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    postgres_user: str = "chatup"
    postgres_password: str = "chatup"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "chatup"

    postgres_pool_min_size: int = 1
    postgres_pool_max_size: int = 8
    postgres_pool_open: bool = True

    openai_api_key: str = ""

    chat_model: str = "gpt-4o-mini"
    summarization_model: str = "gpt-4o-mini"
    memory_model: str = "gpt-4o-mini"
    decision_model: str = "gpt-6-luna"

    memory_debounce_seconds: float = 8.0

    compaction_auto_enabled: bool = True
    compaction_trigger_messages: int = 30
    compaction_trigger_tokens: int = 50000
    compaction_keep_messages: int = 5

    langsmith_tracing: bool = False
    langsmith_endpoint: str = "https://api.smith.langchain.com"
    langsmith_api_key: str = ""
    langsmith_project: str = "chatup"

    e2b_api_key: str = ""
    e2b_enabled: bool = True
    e2b_timeout_seconds: int = 120

    def configure_langsmith(self) -> None:
        """Export LangSmith settings to os.environ so LangChain picks them up."""
        if not self.langsmith_tracing:
            return
        os.environ.setdefault("LANGSMITH_TRACING", "true")
        os.environ.setdefault("LANGSMITH_ENDPOINT", self.langsmith_endpoint)
        if self.langsmith_api_key:
            os.environ.setdefault("LANGSMITH_API_KEY", self.langsmith_api_key)
        os.environ.setdefault("LANGSMITH_PROJECT", self.langsmith_project)

    @property
    def database_url(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def postgres_row_factory(self):
        from psycopg.rows import dict_row

        return dict_row



@lru_cache
def get_settings() -> Settings:
    return Settings()
