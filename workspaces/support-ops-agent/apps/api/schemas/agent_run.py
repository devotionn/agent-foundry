"""Agent run schemas."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class AgentRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    ticket_id: str
    status: str
    total_prompt_tokens: int
    total_completion_tokens: int
    error_message: Optional[str]
    started_at: datetime
    completed_at: Optional[datetime]


class AgentStepResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    node_name: str
    sequence_order: int
    input_summary: Optional[str]
    output_summary: Optional[str]
    llm_model: Optional[str]
    prompt_tokens: Optional[int]
    completion_tokens: Optional[int]
    duration_ms: Optional[int]
    error: Optional[str]
    started_at: datetime
