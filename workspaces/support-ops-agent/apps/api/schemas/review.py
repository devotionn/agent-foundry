"""Review + Draft schemas."""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

# Valid values for the reject partial-resume strategy
ResumeStrategy = Literal["draft_response", "rewrite_query_if_needed", "retrieve_knowledge"]


class ReviewSubmit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str = Field(pattern="^(approve|reject|escalate)$")
    draft_id: str
    version: int = Field(ge=1)

    # approve
    final_reply: Optional[str] = Field(None, max_length=10_000)

    # reject
    reject_reason: Optional[str] = Field(None, max_length=2_000)
    # Which node to resume from on next agent run:
    #   draft_response          — reuse existing evidence, re-draft only
    #   rewrite_query_if_needed — rewrite the search query then re-draft
    #   retrieve_knowledge      — full fresh retrieval + re-draft
    resume_from: Optional[ResumeStrategy] = Field(None)
    # Free-text instruction fed into the next rewrite/draft prompt
    operator_hint: Optional[str] = Field(None, max_length=2_000)

    # escalate
    escalate_to: Optional[str] = Field(None, max_length=128)
    escalate_reason: Optional[str] = Field(None, max_length=2_000)


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    ticket_id: str
    draft_id: str
    reviewer_actor: str
    action: str
    final_reply: Optional[str]
    reject_reason: Optional[str]
    resume_from: Optional[ResumeStrategy]
    operator_hint: Optional[str]
    escalate_to: Optional[str]
    escalate_reason: Optional[str]
    reviewed_at: datetime


class DraftResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    ticket_id: str
    run_id: str
    content: str
    citations: Optional[str]
    char_count: int
    draft_type: str
    version: int
    created_at: datetime
