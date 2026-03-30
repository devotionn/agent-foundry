"""
Pydantic request/response schemas for chat endpoints.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class CitationSchema(BaseModel):
    doc_id: str
    filename: str
    excerpt: str
    chunk_index: int
    score: float


class MessageResponse(BaseModel):
    id: str
    session_id: str
    role: Literal["user", "assistant"]
    content: str
    citations: list[CitationSchema] = []
    is_grounded: bool = False
    latency_ms: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SessionResponse(BaseModel):
    id: str
    knowledge_base_id: str
    title: str
    created_at: datetime
    messages: list[MessageResponse] = []

    model_config = {"from_attributes": True}


class SessionListResponse(BaseModel):
    data: list[SessionResponse]
    total: int


class CreateSessionRequest(BaseModel):
    knowledge_base_id: str = "default"
    title: str = Field(default="New Chat", max_length=256)


class SendMessageRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)


class SendMessageResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse
