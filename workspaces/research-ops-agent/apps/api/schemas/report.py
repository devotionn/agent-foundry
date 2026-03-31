"""Pydantic schemas for ReportDraft responses."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class ReportDraftResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    version: int
    content_markdown: str
    status: str
    review_notes: Optional[str]
    created_at: datetime
