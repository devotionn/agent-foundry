"""Message schemas."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class MessageCreate(BaseModel):
    """Client-submitted message body.  sender/source are NOT accepted from clients;
    they are always derived server-side from the authenticated user and the
    direction of the message.
    """
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1, max_length=10_000)
    direction: str = Field(pattern="^(inbound|outbound)$")
    draft_id: Optional[str] = None


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    ticket_id: str
    direction: str
    body: str
    sender: str
    source: str
    draft_id: Optional[str]
    sent_at: datetime
