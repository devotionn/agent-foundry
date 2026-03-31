"""Pydantic schemas for AuditEvent responses."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class AuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: Optional[str]
    run_id: Optional[str]
    actor: str
    action: str
    payload_json: str
    created_at: datetime
