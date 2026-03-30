"""
Application configuration — loads from environment / .env file.
All settings are validated at startup via Pydantic v2 BaseSettings.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Workspace root = 3 levels up from this file (apps/api/core/config.py)
_WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
_ENV_FILE = _WORKSPACE_ROOT / ".env"

# Also try repo root .env as fallback
_REPO_ENV_FILE = Path(__file__).resolve().parents[5] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(_ENV_FILE), str(_REPO_ENV_FILE)],
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    VERSION: str = "0.1.0"

    # ── LLM / Embedding ────────────────────────────────────────────────────
    DASHSCOPE_API_KEY: str = Field(default="", alias="DASHSCOPE_API_KEY")
    BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    # Separate base URL for embeddings — the coding endpoint doesn't support text-embedding-v1
    EMBEDDING_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    DEFAULT_MODEL: str = "qwen3-coder-plus"
    EMBEDDING_MODEL: str = "text-embedding-v1"
    # "dashscope" = real API; "local" = offline TF-IDF fallback
    EMBEDDING_PROVIDER: str = "dashscope"

    # ── Database ───────────────────────────────────────────────────────────
    DATABASE_URL: str = f"sqlite+aiosqlite:///{_WORKSPACE_ROOT}/storage/app.db"

    # ── Vector store ───────────────────────────────────────────────────────
    CHROMA_PERSIST_DIR: str = str(_WORKSPACE_ROOT / "storage" / "indexes")

    # ── File upload ────────────────────────────────────────────────────────
    UPLOAD_DIR: str = str(_WORKSPACE_ROOT / "storage" / "uploads")
    MAX_UPLOAD_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB

    # ── Security ───────────────────────────────────────────────────────────
    CORS_ORIGINS: str = "http://localhost:3000"
    SECRET_KEY: str = "change-me-in-production"

    # ── Logging ────────────────────────────────────────────────────────────
    LOG_LEVEL: str = "info"
    LOG_FORMAT: str = "pretty"  # "pretty" | "json"

    # ── Rate limiting ──────────────────────────────────────────────────────
    RATE_LIMIT_UPLOAD: str = "10/minute"
    RATE_LIMIT_CHAT: str = "30/minute"
    RATE_LIMIT_DEFAULT: str = "60/minute"

    # ── RAG ────────────────────────────────────────────────────────────────
    CHUNK_SIZE: int = 512          # tokens / chars
    CHUNK_OVERLAP: int = 128
    TOP_K_RETRIEVAL: int = 5
    MIN_RELEVANCE_SCORE: float = 0.25
    MAX_CONTEXT_TURNS: int = 6     # how many prior messages to include
    MAX_QUERY_LENGTH: int = 1000

    @field_validator("EMBEDDING_PROVIDER")
    @classmethod
    def validate_embedding_provider(cls, v: str) -> str:
        allowed = {"dashscope", "local"}
        if v not in allowed:
            raise ValueError(f"EMBEDDING_PROVIDER must be one of {allowed}")
        return v

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def use_local_embeddings(self) -> bool:
        return self.EMBEDDING_PROVIDER == "local" or not self.DASHSCOPE_API_KEY

    def ensure_storage_dirs(self) -> None:
        Path(self.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.CHROMA_PERSIST_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.DATABASE_URL.removeprefix("sqlite+aiosqlite:///")).parent.mkdir(
            parents=True, exist_ok=True
        )


settings = Settings()
settings.ensure_storage_dirs()
