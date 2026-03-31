"""Pydantic schemas for AgentStep responses."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class StepResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    step_name: str
    status: str
    started_at: datetime
    finished_at: Optional[datetime]
    input_summary: Optional[str]
    output_summary: Optional[str]
    error: Optional[str]
    connector_error_type: Optional[str] = None
    connector_retry_count: Optional[int] = None
