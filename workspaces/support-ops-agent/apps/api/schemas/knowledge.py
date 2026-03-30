"""Pydantic schemas for Knowledge API — Phase 3."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

VALID_DOMAINS = {"billing", "technical", "account", "shipping", "general"}


class SourceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    domain: str = Field(
        ...,
        description="Allowed: billing | account | technical | shipping | general",
    )
    description: Optional[str] = Field(None, max_length=2000)


class SourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    domain: str
    description: Optional[str] = None
    is_active: bool
    created_at: datetime


class DocumentCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    content: str = Field(..., min_length=10, max_length=500_000)


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_id: str
    title: str
    content_hash: str
    chunk_count: int
    status: str
    error_message: Optional[str] = None
    created_at: datetime
    indexed_at: Optional[datetime] = None


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    domain: Optional[str] = Field(None, description="Filter by domain")
    n_results: int = Field(6, ge=1, le=20)


class ChunkResult(BaseModel):
    """A retrieved KB chunk with relevance metadata."""

    id: str
    content: str
    source: str
    doc_id: str
    chunk_index: int
    similarity: float
