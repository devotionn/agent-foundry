"""Pydantic schemas for eval endpoints."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class EvalMetrics(BaseModel):
    """Aggregated eval metrics returned by GET /eval/summary."""
    model_config = ConfigDict(extra="ignore")

    # Volume
    total: int

    # Pipeline quality
    hitl_rate: float
    avg_confidence: float
    avg_chunks_retrieved: float
    rewrite_rate: float = 0.0

    # Distribution breakdowns
    category_distribution: dict[str, int] = {}
    retrieval_quality_distribution: dict[str, int] = {}
    first_hit_quality_distribution: dict[str, int] = {}
    draft_type_distribution: dict[str, int] = {}
    hitl_reason_distribution: dict[str, int] = {}
    operator_action_distribution: dict[str, int] = {}

    # Governance / prompt-management dimensions
    prompt_version_distribution: dict[str, int] = {}
    model_distribution: dict[str, int] = {}
    avg_total_duration_ms: float = 0.0
    avg_llm_call_count: float = 0.0
    schema_error_rate: float = 0.0


class AdminSettingsPatch(BaseModel):
    """Allowed fields for PATCH /admin/settings."""
    model_config = ConfigDict(extra="forbid")

    hitl_confidence_threshold: float | None = None
    query_rewrite_max_attempts: int | None = None
    kb_retrieval_n_results: int | None = None
    debug: bool | None = None
