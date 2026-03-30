"""
Traces router — pipeline audit timeline and review history.
Phase 3: real implementation.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from deps import get_current_user, get_db
from models.agent_run import AgentRun, AgentStep
from models.audit_event import AuditEvent
from models.draft import TicketDraft
from models.review import TicketReview
from models.ticket import Ticket

router = APIRouter()


@router.get("/traces/{ticket_id}")
async def get_trace(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
) -> dict:
    """
    Return a unified timeline for a ticket, combining:
    - Audit events (TICKET_CREATED, AGENT_RUN_COMPLETED, TICKET_REVIEWED, etc.)
    - Agent pipeline steps (node-level execution records)
    - Drafts with citations
    - Review decisions

    Items are sorted chronologically.
    """
    # Verify ticket exists
    ticket = await db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail={"error": "NOT_FOUND", "message": f"Ticket {ticket_id} not found"},
        )

    # Audit events
    ae_result = await db.execute(
        select(AuditEvent)
        .where(AuditEvent.ticket_id == ticket_id)
        .order_by(AuditEvent.created_at)
    )
    audit_events = ae_result.scalars().all()

    # Agent runs
    ar_result = await db.execute(
        select(AgentRun)
        .where(AgentRun.ticket_id == ticket_id)
        .order_by(AgentRun.started_at)
    )
    runs = ar_result.scalars().all()

    # Agent steps for all runs
    all_steps: list[AgentStep] = []
    for run in runs:
        step_result = await db.execute(
            select(AgentStep)
            .where(AgentStep.run_id == run.id)
            .order_by(AgentStep.sequence_order)
        )
        all_steps.extend(step_result.scalars().all())

    # Drafts
    draft_result = await db.execute(
        select(TicketDraft)
        .where(TicketDraft.ticket_id == ticket_id)
        .order_by(TicketDraft.created_at.desc())
    )
    drafts = draft_result.scalars().all()

    # Reviews
    review_result = await db.execute(
        select(TicketReview)
        .where(TicketReview.ticket_id == ticket_id)
        .order_by(TicketReview.reviewed_at.desc())
    )
    reviews = review_result.scalars().all()

    # Build timeline
    timeline: list[dict] = []

    for ev in audit_events:
        detail = ev.detail if isinstance(ev.detail, dict) else {}
        timeline.append({
            "type": "audit",
            "action": ev.action,
            "actor": ev.actor,
            "detail": detail,
            "created_at": ev.created_at.isoformat() if ev.created_at else None,
        })

    for step in all_steps:
        output_summary: dict = {}
        try:
            import json as _json
            raw = step.output_summary
            output_summary = _json.loads(raw) if raw else {}
        except Exception:
            pass
        timeline.append({
            "type": "agent_step",
            "run_id": step.run_id,
            "node_name": step.node_name,
            "sequence_order": step.sequence_order,
            "duration_ms": step.duration_ms,
            "llm_model": step.llm_model,
            "prompt_tokens": step.prompt_tokens,
            "completion_tokens": step.completion_tokens,
            "output_summary": output_summary,
            "error": step.error,
            "created_at": step.started_at.isoformat() if step.started_at else None,
        })

    # Sort by timestamp (None values sort last)
    timeline.sort(key=lambda x: x.get("created_at") or "9999")

    # Collect risk/policy signal from the most recent AGENT_RUN_COMPLETED audit event
    risk_flags: list = []
    policy_flags: list = []
    hitl_reason: str | None = None
    for ev in reversed(audit_events):
        if ev.action == "AGENT_RUN_COMPLETED":
            detail = ev.detail if isinstance(ev.detail, dict) else {}
            risk_flags = detail.get("risk_flags") or []
            policy_flags = detail.get("policy_flags") or []
            hitl_reason = detail.get("hitl_reason")
            break

    return {
        "ticket_id": ticket_id,
        "ticket_status": ticket.status,
        "risk_level": getattr(ticket, "risk_level", None),
        "risk_flags": risk_flags,
        "policy_flags": policy_flags,
        "hitl_reason": hitl_reason,
        "timeline": timeline,
        "runs": [
            {
                "id": r.id,
                "status": r.status,
                "total_prompt_tokens": r.total_prompt_tokens,
                "total_completion_tokens": r.total_completion_tokens,
                "error_message": r.error_message,
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            }
            for r in runs
        ],
        "drafts": [
            {
                "id": d.id,
                "content": d.content,
                "citations": d.citations,
                "draft_type": d.draft_type,
                "char_count": d.char_count,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in drafts
        ],
        "reviews": [
            {
                "id": r.id,
                "action": r.action,
                "reviewer_actor": r.reviewer_actor,
                "final_reply": r.final_reply,
                "reject_reason": r.reject_reason,
                "escalate_to": r.escalate_to,
                "escalate_reason": r.escalate_reason,
                "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
            }
            for r in reviews
        ],
    }


@router.get("/traces/{ticket_id}/review")
async def get_review_trace(
    ticket_id: str,
    db: AsyncSession = Depends(get_db),
    _current_user=Depends(get_current_user),
) -> dict:
    """
    Compact review-focused trace: latest draft + all review decisions.
    Useful for the frontend review panel to show what was approved/rejected and why.
    """
    ticket = await db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail={"error": "NOT_FOUND", "message": f"Ticket {ticket_id} not found"},
        )

    # Latest draft
    draft_result = await db.execute(
        select(TicketDraft)
        .where(TicketDraft.ticket_id == ticket_id)
        .order_by(TicketDraft.created_at.desc())
        .limit(1)
    )
    latest_draft = draft_result.scalar_one_or_none()

    # All reviews for this ticket
    review_result = await db.execute(
        select(TicketReview)
        .where(TicketReview.ticket_id == ticket_id)
        .order_by(TicketReview.reviewed_at.desc())
    )
    reviews = review_result.scalars().all()

    return {
        "ticket_id": ticket_id,
        "ticket_status": ticket.status,
        "latest_draft": (
            {
                "id": latest_draft.id,
                "content": latest_draft.content,
                "citations": latest_draft.citations,
                "draft_type": latest_draft.draft_type,
                "char_count": latest_draft.char_count,
                "created_at": latest_draft.created_at.isoformat() if latest_draft.created_at else None,
            }
            if latest_draft
            else None
        ),
        "reviews": [
            {
                "id": r.id,
                "action": r.action,
                "reviewer_actor": r.reviewer_actor,
                "final_reply": r.final_reply,
                "reject_reason": r.reject_reason,
                "escalate_to": r.escalate_to,
                "escalate_reason": r.escalate_reason,
                "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
            }
            for r in reviews
        ],
    }
