"""
Tests for ORM models — schema correctness, defaults, constraints.
"""
import pytest
from datetime import datetime


@pytest.mark.asyncio
async def test_ticket_model_defaults(db_session):
    """Ticket created with minimal fields should have correct defaults."""
    from models.ticket import Ticket

    ticket = Ticket(
        id="t-test-001",
        subject="Test ticket",
        body="This is a test.",
        customer_email="test@example.com",
    )
    db_session.add(ticket)
    await db_session.commit()
    await db_session.refresh(ticket)

    assert ticket.status == "OPEN"
    assert ticket.version == 1
    assert ticket.category is None
    assert ticket.priority is None
    assert ticket.source_channel == "api"
    assert ticket.created_at is not None
    # SQLite drops tzinfo on read-back; just verify the field is populated
    assert isinstance(ticket.created_at, datetime)


@pytest.mark.asyncio
async def test_user_model_defaults(db_session):
    from models.user import User

    user = User(
        id="u-test-001",
        email="user@example.com",
        display_name="Test User",
        role="operator",
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)

    assert user.is_active is True
    assert user.api_key_hash is None


@pytest.mark.asyncio
async def test_audit_event_append(db_session):
    from models.audit_event import AuditEvent

    evt = AuditEvent(
        id="evt-test-001",
        ticket_id="t-test-001",
        actor="agent",
        action="TICKET_CREATED",
        detail='{"note": "test"}',
    )
    db_session.add(evt)
    await db_session.commit()
    await db_session.refresh(evt)

    assert evt.created_at is not None
    assert evt.actor == "agent"


@pytest.mark.asyncio
async def test_audit_event_immutable(db_session):
    """Attempting to update an AuditEvent must raise RuntimeError."""
    from models.audit_event import AuditEvent

    evt = AuditEvent(
        id="evt-test-002",
        actor="agent",
        action="AGENT_RUN_STARTED",
    )
    db_session.add(evt)
    await db_session.commit()

    with pytest.raises(RuntimeError, match="append-only"):
        evt.action = "TAMPERED"
        await db_session.flush()


@pytest.mark.asyncio
async def test_agent_run_model(db_session):
    from models.agent_run import AgentRun

    run = AgentRun(
        id="run-test-001",
        ticket_id="t-test-001",
    )
    db_session.add(run)
    await db_session.commit()
    await db_session.refresh(run)

    assert run.status == "QUEUED"
    assert run.total_prompt_tokens == 0
    assert run.total_completion_tokens == 0
    assert run.completed_at is None
