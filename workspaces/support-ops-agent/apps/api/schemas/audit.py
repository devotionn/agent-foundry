"""Pydantic schemas for audit endpoints."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator


class AuditEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    ticket_id: str | None
    actor: str
    action: str
    detail: dict[str, Any] | None
    created_at: datetime

    @field_validator("detail", mode="before")
    @classmethod
    def parse_detail(cls, v: Any) -> Any:
        if isinstance(v, str):
            try:
                return json.loads(v)
            except Exception:
                return {"raw": v}
        return v


class AuditListResponse(BaseModel):
    items: list[AuditEventResponse]
    total: int
    offset: int
    limit: int
