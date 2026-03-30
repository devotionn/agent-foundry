"""Pydantic schemas for eval endpoints."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class EvalMetrics(BaseModel):
    """Aggregated eval metrics returned by GET /eval/summary."""
    model_config = ConfigDict(extra="ignore")

    total: int
    hitl_rate: float
    avg_confidence: float
    avg_chunks_retrieved: float
    category_distribution: dict[str, int]
    retrieval_quality_distribution: dict[str, int]
    draft_type_distribution: dict[str, int]
    hitl_reason_distribution: dict[str, int]
    operator_action_distribution: dict[str, int]


class AdminSettingsPatch(BaseModel):
    """Allowed fields for PATCH /admin/settings."""
    model_config = ConfigDict(extra="forbid")

    hitl_confidence_threshold: float | None = None
    query_rewrite_max_attempts: int | None = None
    kb_retrieval_n_results: int | None = None
    debug: bool | None = None
