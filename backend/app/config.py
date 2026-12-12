"""Runtime configuration, read from environment variables (12-factor)."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_MODELS = {"anthropic": "claude-opus-5-5", "openai": "gpt-5.4-mini"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://meetings:meetings@localhost:5433/meetings"
    cors_origins: list[str] = ["http://localhost:3000"]
    log_level: str = "INFO"

    # LLM. The key is optional so the app can boot, index and search without it;
    # chat and insight extraction report a clear error until it is set.
    # LLM_PROVIDER picks the adapter; "auto" uses whichever key is set (Anthropic first).
    llm_provider: Literal["auto", "anthropic", "openai"] = "auto"
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    # Empty means "the provider's default" (see DEFAULT_MODELS).
    chat_model: str | None = None
    chat_effort: str = "low"  # Anthropic only; the OpenAI chat path runs without reasoning
    extraction_model: str | None = None
    extraction_effort: str = "medium"
    enable_refusal_fallback: bool = True  # Anthropic only

    # Embeddings run locally (ONNX), so no second API key is needed.
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dimensions: int = 384

    # Chunking
    chunk_target_words: int = 180
    chunk_overlap_utterances: int = 1

    # Retrieval
    retrieval_candidates: int = 20
    retrieval_top_k: int = 6
    rrf_k: int = 60

    # Guardrails
    max_upload_bytes: int = 2_000_000
    max_question_chars: int = 2_000
    max_history_messages: int = 8
    max_tool_iterations: int = 5

    @property
    def provider(self) -> str | None:
        """The provider in use, or None when no usable key is configured."""
        keys = {"anthropic": self.anthropic_api_key, "openai": self.openai_api_key}
        if self.llm_provider != "auto":
            return self.llm_provider if keys[self.llm_provider] else None
        return next((name for name, key in keys.items() if key), None)

    @property
    def resolved_chat_model(self) -> str | None:
        return self.chat_model or DEFAULT_MODELS.get(self.provider or "")

    @property
    def resolved_extraction_model(self) -> str | None:
        return self.extraction_model or DEFAULT_MODELS.get(self.provider or "")


@lru_cache
def get_settings() -> Settings:
    return Settings()
