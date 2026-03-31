"""Pydantic schemas for ResearchRun responses."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class RunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    status: str
    current_step: Optional[str]
    planner_version: str
    prompt_version: str
    model_name: str
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    last_error: Optional[str]
    created_at: datetime
    resume_from: Optional[str] = None
    operator_note: Optional[str] = None
    parent_run_id: Optional[str] = None
