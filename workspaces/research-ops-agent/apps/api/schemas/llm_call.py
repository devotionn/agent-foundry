"""Pydantic schemas for LlmCall governance records."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class LlmCallResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    node_name: str
    model_name: str
    prompt_version: str
    temperature: float
    max_tokens: int
    prompt_tokens: int
    completion_tokens: int
    duration_ms: float
    error_type: Optional[str]
    prompt_text: Optional[str] = None
    completion_text: Optional[str] = None
    # True when store_full_prompts was on at write time; allows clients to
    # distinguish "storage off" (False) from "call failed" (True + error_type set).
    storage_was_enabled: bool = False
    created_at: datetime


class LlmCallsResponse(BaseModel):
    """Wrapper for the /llm-calls endpoint so callers can see whether prompt
    storage was enabled at the time this response was generated."""
    prompt_storage_enabled: bool
    records: list[LlmCallResponse]
