"""Ticket request/response schemas."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class TicketCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str = Field(min_length=1, max_length=500)
    body: str = Field(min_length=1, max_length=10_000)
    customer_email: EmailStr
    source_channel: str = Field(default="api", pattern="^(api|email|slack)$")
    idempotency_key: Optional[str] = Field(None, max_length=128)


class TicketResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    subject: str
    body: str
    customer_email: str
    source_channel: str
    status: str
    category: Optional[str]
    sub_category: Optional[str]
    confidence: Optional[float]
    priority: Optional[str]
    current_run_id: Optional[str]
    escalation_reason: Optional[str]
    escalated_to: Optional[str]
    version: int
    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime]


class TicketListResponse(BaseModel):
    items: list[TicketResponse]
    total: int
    offset: int
    limit: int

