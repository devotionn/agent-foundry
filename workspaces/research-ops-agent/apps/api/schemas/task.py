"""Pydantic schemas for ResearchTask requests and responses."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

VALID_PRIORITIES = frozenset({"LOW", "MEDIUM", "HIGH", "URGENT"})
VALID_STATUSES = frozenset({"PENDING", "IN_PROGRESS", "COMPLETED", "FAILED", "CANCELLED"})


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=500)
    brief: str = Field(min_length=1, max_length=10_000)
    priority: str = Field(default="MEDIUM")
    requested_by: Optional[str] = Field(None, max_length=256)

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str) -> str:
        if v not in VALID_PRIORITIES:
            raise ValueError(f"priority must be one of {sorted(VALID_PRIORITIES)}")
        return v


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    brief: str
    status: str
    priority: str
    requested_by: Optional[str]
    created_at: datetime
    updated_at: datetime


class TaskListResponse(BaseModel):
    items: list[TaskResponse]
    total: int
    offset: int
    limit: int
