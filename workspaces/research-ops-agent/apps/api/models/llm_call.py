"""ORM model: LlmCall — per-LLM-invocation governance record.

One row is written for every node that makes an LLM call during a run.
Used for cost accounting, regression testing, and audit compliance.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from apps.api.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class LlmCall(Base):
    __tablename__ = "llm_calls"

    # ── Identity ──────────────────────────────────────────
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)

    # ── Node that made the call ───────────────────────────
    node_name: Mapped[str] = mapped_column(String(128), nullable=False)

    # ── Model governance ─────────────────────────────────
    model_name: Mapped[str] = mapped_column(String(128), nullable=False, default="mock")
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False, default="v0")
    temperature: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=4096)

    # ── Token accounting ──────────────────────────────────
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # ── Performance ───────────────────────────────────────
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    # ── Error (null = success) ────────────────────────────
    error_type: Mapped[str | None] = mapped_column(String(128), nullable=True)

    # ── Optional prompt storage (requires store_full_prompts=true) ────────
    prompt_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    completion_text: Mapped[str | None] = mapped_column(Text, nullable=True)    # Whether store_full_prompts was True at the time this record was written.
    # Stored per-call so clients can interpret null text fields correctly:
    #   False  → storage was off; text was never captured.
    #   True   → storage was on; null completion means the LLM call failed.
    storage_was_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    # ── Timestamp ─────────────────────────────────────────
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )
