"""
Integration tests for the full HITL review flow — Phase 3.
Tests the complete path: ticket creation → agent run → review.
"""
import hashlib
import uuid
from unittest.mock import AsyncMock, patch

import pytest


def _sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


async def _operator_headers(db_session):
    from models.user import User
    raw_key = f"op-{uuid.uuid4()}"
    user = User(
        id=str(uuid.uuid4()),
        email=f"op_{uuid.uuid4().hex[:6]}@test.com",
        display_name="Operator",
        role="operator",
        api_key_hash=_sha256(raw_key),
    )
    db_session.add(user)
    await db_session.flush()
    return {"X-API-Key": raw_key}


@pytest.mark.asyncio
async def test_full_hitl_approve_flow(db_session):
    """
    Simulate complete HITL flow without HTTP:
    1. Create ticket
    2. Classify + route → PENDING_REVIEW
    3. Operator approves
    4. Ticket transitions to APPROVED
    """
    from models.draft import TicketDraft
    from models.ticket import Ticket
    from services.review_service import ReviewService

    # Create ticket in PENDING_REVIEW (simulating post-agent state)
    ticket_id = str(uuid.uuid4())
    ticket = Ticket(
        id=ticket_id,
        subject="Billing question",
        body="I need a refund please.",
        customer_email="c@example.com",
        source_channel="api",
        status="PENDING_REVIEW",
        category="billing",
        priority="MEDIUM",
        version=1,
    )
    db_session.add(ticket)

    draft = TicketDraft(
        id=str(uuid.uuid4()),
        ticket_id=ticket_id,
        run_id=str(uuid.uuid4()),
        content="Thank you for contacting us. We will process your refund.",
        citations="[]",
        char_count=55,
        draft_type="template",
    )
    db_session.add(draft)
    await db_session.flush()

    svc = ReviewService(db_session)
    review = await svc.submit(
        ticket_id=ticket_id,
        payload={
            "action": "approve",
            "draft_id": draft.id,
            "version": 1,
            "final_reply": "Thank you for your patience. Your refund of $29.99 will be processed within 5 business days.",
        },
        actor="operator:alice",
    )

    assert review.action == "approve"
    assert ticket.status == "APPROVED"

    # Verify outbound message was created
    from sqlalchemy import select
    from models.message import TicketMessage

    msg_result = await db_session.execute(
        select(TicketMessage).where(TicketMessage.ticket_id == ticket_id)
    )
    messages = msg_result.scalars().all()
    outbound = [m for m in messages if m.direction == "outbound"]
    assert len(outbound) == 1
    assert "refund" in outbound[0].body.lower()


@pytest.mark.asyncio
async def test_escalate_flow_sets_ticket_escalated(db_session):
    """High-risk ticket gets escalated with required reason."""
    from models.draft import TicketDraft
    from models.ticket import Ticket
    from services.review_service import ReviewService

    ticket_id = str(uuid.uuid4())
    ticket = Ticket(
        id=ticket_id,
        subject="Lawsuit threat",
        body="I will take legal action if not resolved immediately.",
        customer_email="angry@example.com",
        source_channel="email",
        status="PENDING_REVIEW",
        version=1,
    )
    db_session.add(ticket)
    draft = TicketDraft(
        id=str(uuid.uuid4()),
        ticket_id=ticket_id,
        run_id=str(uuid.uuid4()),
        content="We are reviewing your case.",
        citations="[]",
        char_count=35,
        draft_type="template",
    )
    db_session.add(draft)
    await db_session.flush()

    svc = ReviewService(db_session)
    review = await svc.submit(
        ticket_id=ticket_id,
        payload={
            "action": "escalate",
            "draft_id": draft.id,
            "version": 1,
            "escalate_to": "legal-team",
            "escalate_reason": "Customer threatened legal action.",
        },
        actor="operator:manager",
    )

    assert ticket.status == "ESCALATED"
    assert ticket.escalation_reason == "Customer threatened legal action."
    assert ticket.escalated_to == "legal-team"


@pytest.mark.asyncio
async def test_audit_events_written_on_review(db_session):
    """Review decisions must produce audit events."""
    from models.audit_event import AuditEvent
    from models.draft import TicketDraft
    from models.ticket import Ticket
    from services.review_service import ReviewService
    from sqlalchemy import select

    ticket_id = str(uuid.uuid4())
    ticket = Ticket(
        id=ticket_id,
        subject="Audit test",
        body="Test body",
        customer_email="audit@test.com",
        source_channel="api",
        status="AUTO_DRAFT",
        version=1,
    )
    db_session.add(ticket)
    draft = TicketDraft(
        id=str(uuid.uuid4()),
        ticket_id=ticket_id,
        run_id=str(uuid.uuid4()),
        content="Draft content",
        citations="[]",
        char_count=13,
        draft_type="template",
    )
    db_session.add(draft)
    await db_session.flush()

    svc = ReviewService(db_session)
    await svc.submit(
        ticket_id=ticket_id,
        payload={"action": "approve", "draft_id": draft.id, "version": 1},
        actor="operator:audit_tester",
    )

    result = await db_session.execute(
        select(AuditEvent)
        .where(AuditEvent.ticket_id == ticket_id)
        .where(AuditEvent.action == "TICKET_REVIEWED")
    )
    events = result.scalars().all()
    assert len(events) == 1
    assert events[0].actor == "operator:audit_tester"
    import json as _json
    detail = events[0].detail if isinstance(events[0].detail, dict) else _json.loads(events[0].detail)
    assert detail["action"] == "approve"
