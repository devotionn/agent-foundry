"""
Application settings — reads from environment variables / .env file.
All configuration is centralised here; no os.getenv() calls elsewhere.
"""
from functools import lru_cache
from typing import Annotated

from pydantic import AnyHttpUrl, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── LLM / Embedding ───────────────────────────────────
    dashscope_api_key: str = Field(..., description="DashScope API key (required)")
    llm_model: str = "qwen-plus"
    embedding_model: str = "text-embedding-v1"
    dashscope_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    # ── Database ──────────────────────────────────────────
    # Production: postgresql+asyncpg://user:pass@host/db
    # Dev/test:   sqlite+aiosqlite:///./data/support_ops.db (default)
    database_url: str = "sqlite+aiosqlite:///./data/support_ops.db"

    # When true, call Base.metadata.create_all() on startup instead of
    # requiring explicit Alembic migrations.  Set False in production.
    create_db_on_startup: bool = True

    # ── ChromaDB ──────────────────────────────────────────
    chroma_persist_dir: str = "./data/chroma"
    chroma_collection: str = "kb_docs"

    # ── API ───────────────────────────────────────────────
    api_port: int = 8000
    api_prefix: str = "/api/v1"
    log_level: str = "INFO"
    debug: bool = False
    cors_origins: list[str] = ["http://localhost:3000"]

    # ── Agent Pipeline ────────────────────────────────────
    hitl_confidence_threshold: float = Field(0.75, ge=0.0, le=1.0)
    kb_retrieval_n_results: int = Field(6, ge=1, le=20)
    kb_grade_min_relevance: float = Field(0.4, ge=0.0, le=1.0)
    query_rewrite_max_attempts: int = Field(1, ge=0, le=3)

    # ── Dev / Debug ───────────────────────────────────────
    store_full_prompt: bool = False
    eval_mock_llm: bool = False

    @field_validator("create_db_on_startup", mode="before")
    @classmethod
    def parse_create_db(cls, v) -> bool:
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            return v.lower() in ("1", "true", "yes", "on")
        return bool(v)

    @field_validator("debug", mode="before")
    @classmethod
    def parse_debug(cls, v) -> bool:
        """Accept bool, '1'/'true'/'yes'/'on' as True; anything else is False.

        This prevents env vars like DEBUG=release (common in some CI/CD setups)
        from crashing Settings validation.
        """
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            return v.lower() in ("1", "true", "yes", "on")
        return bool(v)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors(cls, v):
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        valid = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = v.upper()
        if upper not in valid:
            raise ValueError(f"log_level must be one of {valid}")
        return upper


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton — call get_settings() anywhere."""
    return Settings()
