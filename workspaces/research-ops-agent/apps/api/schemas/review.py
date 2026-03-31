"""Pydantic schemas for review requests and responses."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator

VALID_ACTIONS = frozenset({"approve", "reject", "request_rerun"})


class ReviewCreate(BaseModel):
    """Request body for POST /v1/runs/{id}/review."""
    model_config = ConfigDict(extra="forbid")

    # approve | reject | request_rerun
    action: str
    reviewer: str
    # Required for reject / request_rerun; optional for approve
    notes: Optional[str] = None
    # Partial resume: only meaningful when action == "request_rerun"
    # Valid values: None | "plan_research" | "route_tools" | "draft_report"
    resume_from: Optional[str] = None
    # Operator instruction forwarded into the new run's state
    operator_note: Optional[str] = None

    @field_validator("action")
    @classmethod
    def validate_action(cls, v: str) -> str:
        if v not in VALID_ACTIONS:
            raise ValueError(f"action must be one of {sorted(VALID_ACTIONS)}")
        return v

    @field_validator("resume_from")
    @classmethod
    def validate_resume_from(cls, v: Optional[str]) -> Optional[str]:
        valid = {None, "plan_research", "route_tools", "draft_report", "synthesize_findings"}
        if v not in valid:
            raise ValueError(f"resume_from must be one of {sorted(s for s in valid if s)!r} or null")
        return v


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    draft_id: Optional[str]
    action: str
    reviewer: str
    notes: Optional[str]
    new_run_id: Optional[str]
    created_at: datetime
