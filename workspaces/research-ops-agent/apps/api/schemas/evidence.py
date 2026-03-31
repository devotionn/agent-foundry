"""Pydantic schemas for EvidenceItem responses."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EvidenceItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    source_type: str
    source_uri: str
    title: str
    excerpt: str
    score: float
    domain: str
    metadata_json: str
    retrieved_at: datetime
