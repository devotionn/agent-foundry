"""Unit/integration tests for ReviewService — Phase 3."""
import uuid
from datetime import datetime, timezone

import pytest

from models.draft import TicketDraft
from models.ticket import Ticket
from models.user import User
from services.review_service import ReviewService


def _make_ticket(db_session, status="PENDING_REVIEW") -> Ticket:
    t = Ticket(
        id=str(uuid.uuid4()),
        subject="test subject",
        body="test body",
        customer_email="c@test.com",
        source_channel="api",
        status=status,
        version=1,
    )
    db_session.add(t)
    return t


def _make_draft(db_session, ticket_id: str) -> TicketDraft:
    d = TicketDraft(
        id=str(uuid.uuid4()),
        ticket_id=ticket_id,
        run_id=str(uuid.uuid4()),
        content="Draft reply: here is the answer.",
        citations="[]",
        char_count=35,
        draft_type="template",
    )
    db_session.add(d)
    return d


@pytest.mark.asyncio
async def test_approve_transitions_to_approved(db_session):
    ticket = _make_ticket(db_session)
    draft = _make_draft(db_session, ticket.id)
    await db_session.flush()

    svc = ReviewService(db_session)
    review = await svc.submit(
        ticket_id=ticket.id,
        payload={
            "action": "approve",
            "draft_id": draft.id,
            "version": ticket.version,
        },
        actor="operator:test",
    )

    assert review.action == "approve"
    assert ticket.status == "APPROVED"
    assert ticket.version == 2


@pytest.mark.asyncio
async def test_approve_with_final_reply_creates_outbound_message(db_session):
    from models.message import TicketMessage
    from sqlalchemy import select

    ticket = _make_ticket(db_session)
    draft = _make_draft(db_session, ticket.id)
    await db_session.flush()

    svc = ReviewService(db_session)
    await svc.submit(
        ticket_id=ticket.id,
        payload={
            "action": "approve",
            "draft_id": draft.id,
            "version": ticket.version,
            "final_reply": "Dear customer, here is a personalized reply.",
        },
        actor="operator:alice",
    )

    result = await db_session.execute(
        select(TicketMessage).where(TicketMessage.ticket_id == ticket.id)
    )
    messages = result.scalars().all()
    assert len(messages) == 1
    assert messages[0].direction == "outbound"
    assert "personalized reply" in messages[0].body
    assert messages[0].sender == "operator:alice"


@pytest.mark.asyncio
async def test_reject_keeps_pending_review(db_session):
    ticket = _make_ticket(db_session)
    draft = _make_draft(db_session, ticket.id)
    await db_session.flush()

    svc = ReviewService(db_session)
    review = await svc.submit(
        ticket_id=ticket.id,
        payload={
            "action": "reject",
            "draft_id": draft.id,
            "version": ticket.version,
            "reject_reason": "Response was inaccurate.",
        },
        actor="operator:bob",
    )

    assert review.action == "reject"
    assert ticket.status == "PENDING_REVIEW"
    assert ticket.version == 2


@pytest.mark.asyncio
async def test_escalate_transitions_to_escalated(db_session):
    ticket = _make_ticket(db_session)
    draft = _make_draft(db_session, ticket.id)
    await db_session.flush()

    svc = ReviewService(db_session)
    review = await svc.submit(
        ticket_id=ticket.id,
        payload={
            "action": "escalate",
            "draft_id": draft.id,
            "version": ticket.version,
            "escalate_to": "legal-team",
            "escalate_reason": "Customer threatened legal action.",
        },
        actor="operator:carol",
    )

    assert review.action == "escalate"
    assert ticket.status == "ESCALATED"
    assert ticket.escalation_reason == "Customer threatened legal action."
    assert ticket.escalated_to == "legal-team"


@pytest.mark.asyncio
async def test_escalate_requires_reason(db_session):
    from fastapi import HTTPException

    ticket = _make_ticket(db_session)
    draft = _make_draft(db_session, ticket.id)
    await db_session.flush()

    svc = ReviewService(db_session)
    with pytest.raises(HTTPException) as exc_info:
        await svc.submit(
            ticket_id=ticket.id,
            payload={
                "action": "escalate",
                "draft_id": draft.id,
                "version": ticket.version,
            },
            actor="operator:dave",
        )
    assert exc_info.value.status_code == 422


@pytest.mark.asyncio
async def test_invalid_action_raises_422(db_session):
    from fastapi import HTTPException

    ticket = _make_ticket(db_session)
    draft = _make_draft(db_session, ticket.id)
    await db_session.flush()

    svc = ReviewService(db_session)
    with pytest.raises(HTTPException) as exc_info:
        await svc.submit(
            ticket_id=ticket.id,
            payload={"action": "delete_ticket", "draft_id": draft.id, "version": 1},
            actor="operator:eve",
        )
    assert exc_info.value.status_code == 422


@pytest.mark.asyncio
async def test_review_on_non_reviewable_ticket_raises_400(db_session):
    from fastapi import HTTPException

    ticket = _make_ticket(db_session, status="OPEN")
    draft = _make_draft(db_session, ticket.id)
    await db_session.flush()

    svc = ReviewService(db_session)
    with pytest.raises(HTTPException) as exc_info:
        await svc.submit(
            ticket_id=ticket.id,
            payload={"action": "approve", "draft_id": draft.id, "version": 1},
            actor="operator:frank",
        )
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_draft_not_found_raises_404(db_session):
    from fastapi import HTTPException

    ticket = _make_ticket(db_session)
    await db_session.flush()

    svc = ReviewService(db_session)
    nonexistent_draft = str(uuid.uuid4())
    with pytest.raises(HTTPException) as exc_info:
        await svc.submit(
            ticket_id=ticket.id,
            payload={"action": "approve", "draft_id": nonexistent_draft, "version": 1},
            actor="operator:grace",
        )
    assert exc_info.value.status_code == 404


# ── New Phase 4 tests ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_approve_as_is_uses_draft_content_outbound_message(db_session):
    """Approve without a final_reply → outbound message body == draft.content."""
    from models.message import TicketMessage
    from sqlalchemy import select

    ticket = _make_ticket(db_session)
    draft = _make_draft(db_session, ticket.id)
    await db_session.flush()

    svc = ReviewService(db_session)
    review = await svc.submit(
        ticket_id=ticket.id,
        payload={
            "action": "approve",
            "draft_id": draft.id,
            "version": ticket.version,
            # No final_reply — approve as-is
        },
        actor="operator:hitl",
    )

    assert review.action == "approve"
    assert ticket.status == "APPROVED"

    result = await db_session.execute(
        select(TicketMessage).where(TicketMessage.ticket_id == ticket.id)
    )
    messages = result.scalars().all()
    assert len(messages) == 1, "outbound message must always be created on approve"
    assert messages[0].direction == "outbound"
    assert messages[0].body == draft.content


@pytest.mark.asyncio
async def test_approve_stale_version_raises_409(db_session):
    """Submitting a review with an outdated version must raise 409."""
    from fastapi import HTTPException

    ticket = _make_ticket(db_session)
    draft = _make_draft(db_session, ticket.id)
    await db_session.flush()

    # Simulate the ticket being modified between when the operator loaded and reviewed it
    ticket.version = 5
    await db_session.flush()

    svc = ReviewService(db_session)
    with pytest.raises(HTTPException) as exc_info:
        await svc.submit(
            ticket_id=ticket.id,
            payload={
                "action": "approve",
                "draft_id": draft.id,
                "version": 1,  # stale — actual version is 5
            },
            actor="operator:stale",
        )
    assert exc_info.value.status_code == 409
    assert exc_info.value.detail["error"] == "CONCURRENT_MODIFICATION"
    assert exc_info.value.detail["current_version"] == 5


@pytest.mark.asyncio
async def test_approve_writes_eval_operator_feedback(db_session):
    """After approve the EvalResult row for the run is updated with operator_action."""
    from models.agent_run import AgentRun
    from repositories.eval_repo import EvalRepository

    ticket = _make_ticket(db_session)
    draft = _make_draft(db_session, ticket.id)

    # Create a fake agent run referenced by the ticket
    run = AgentRun(
        id=str(uuid.uuid4()),
        ticket_id=ticket.id,
        status="COMPLETED",
    )
    db_session.add(run)
    ticket.current_run_id = run.id
    await db_session.flush()

    # Create an eval_result row for that run
    eval_repo = EvalRepository(db_session)
    eval_row = await eval_repo.create({
        "run_id": run.id,
        "ticket_id": ticket.id,
        "hitl_triggered": True,
        "hitl_reason": "low_confidence",
        "classify_confidence": 0.55,
    })
    await db_session.flush()

    svc = ReviewService(db_session)
    await svc.submit(
        ticket_id=ticket.id,
        payload={
            "action": "approve",
            "draft_id": draft.id,
            "version": ticket.version,
        },
        actor="operator:eval-test",
    )

    await db_session.refresh(eval_row)
    assert eval_row.operator_action == "approve"
    assert eval_row.operator_edited is False  # no final_reply supplied → as-is
