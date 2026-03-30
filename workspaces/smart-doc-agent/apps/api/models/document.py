"""
Pydantic request/response schemas for document endpoints.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DocumentResponse(BaseModel):
    id: str
    filename: str
    knowledge_base_id: str
    status: Literal["pending", "processing", "ready", "error"]
    chunk_count: int
    file_size: int
    error_message: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class DocumentListResponse(BaseModel):
    data: list[DocumentResponse]
    total: int


class UploadResponse(BaseModel):
    data: DocumentResponse
    message: str = "Document uploaded and queued for processing."


class DeleteResponse(BaseModel):
    message: str
