"""
Integration test: audit logger writes to DB correctly.
"""
import pytest


@pytest.mark.asyncio
async def test_append_event_writes_row(db_session):
    from audit.logger import append_event
    from models.audit_event import AuditEvent
    from sqlalchemy import select

    await append_event(
        db=db_session,
        action="TICKET_CREATED",
        actor="operator:ab12",
        ticket_id="t-audit-001",
        detail={"subject": "test ticket"},
    )
    await db_session.commit()

    result = await db_session.execute(
        select(AuditEvent).where(AuditEvent.ticket_id == "t-audit-001")
    )
    events = result.scalars().all()
    assert len(events) == 1
    assert events[0].action == "TICKET_CREATED"
    assert events[0].actor == "operator:ab12"


@pytest.mark.asyncio
async def test_append_event_null_ticket_id(db_session):
    """Audit events not tied to a ticket (e.g. SETTINGS_CHANGED) must work."""
    from audit.logger import append_event

    await append_event(
        db=db_session,
        action="SETTINGS_CHANGED",
        actor="admin:ff00",
        detail={"key": "HITL_CONFIDENCE_THRESHOLD", "old": "0.75", "new": "0.80"},
    )
    await db_session.commit()  # no assertion needed — just must not raise


@pytest.mark.asyncio
async def test_audit_event_immutability_guard(db_session):
    """Modifying an AuditEvent must raise RuntimeError at the ORM level."""
    from audit.logger import append_event

    await append_event(
        db=db_session,
        action="AGENT_RUN_STARTED",
        actor="agent",
        ticket_id="t-audit-002",
    )
    await db_session.commit()

    from models.audit_event import AuditEvent
    from sqlalchemy import select
    result = await db_session.execute(
        select(AuditEvent).where(AuditEvent.ticket_id == "t-audit-002")
    )
    evt = result.scalar_one()

    with pytest.raises(RuntimeError, match="append-only"):
        evt.action = "TAMPERED"
        await db_session.flush()
