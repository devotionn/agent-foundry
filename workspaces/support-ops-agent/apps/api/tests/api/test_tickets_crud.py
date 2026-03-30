"""
API contract tests for ticket CRUD and agent run trigger — Phase 3.
Uses the async test client with auth headers injected.
"""
import hashlib
import uuid

import pytest


def _sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


async def _make_authed_client(client, db_session, role="operator"):
    """Create a test user + return headers with a valid API key."""
    from models.user import User
    raw_key = f"test-key-{uuid.uuid4()}"
    user = User(
        id=str(uuid.uuid4()),
        email=f"test_{uuid.uuid4().hex[:6]}@test.com",
        display_name="Test Operator",
        role=role,
        api_key_hash=_sha256(raw_key),
    )
    db_session.add(user)
    await db_session.flush()
    return {"X-API-Key": raw_key}


@pytest.mark.asyncio
async def test_create_ticket_returns_201(client, db_session):
    headers = await _make_authed_client(client, db_session)
    resp = await client.post(
        "/api/v1/tickets",
        json={
            "subject": "Billing issue Phase 3",
            "body": "I was charged twice this month.",
            "customer_email": "cust@example.com",
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["subject"] == "Billing issue Phase 3"
    assert data["status"] == "OPEN"
    assert "id" in data


@pytest.mark.asyncio
async def test_get_ticket_returns_200(client, db_session):
    headers = await _make_authed_client(client, db_session)
    # Create first
    create_resp = await client.post(
        "/api/v1/tickets",
        json={"subject": "Get test", "body": "body text", "customer_email": "a@b.com"},
        headers=headers,
    )
    ticket_id = create_resp.json()["id"]

    resp = await client.get(f"/api/v1/tickets/{ticket_id}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["id"] == ticket_id


@pytest.mark.asyncio
async def test_list_tickets_returns_paginated(client, db_session):
    headers = await _make_authed_client(client, db_session)
    # Create two tickets
    for i in range(2):
        await client.post(
            "/api/v1/tickets",
            json={"subject": f"Ticket {i}", "body": "body", "customer_email": "c@d.com"},
            headers=headers,
        )
    resp = await client.get("/api/v1/tickets?limit=10&offset=0", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert isinstance(data["items"], list)
    assert "total" in data
    assert data["total"] >= 2


@pytest.mark.asyncio
async def test_list_tickets_requires_auth(client):
    resp = await client.get("/api/v1/tickets")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_trigger_agent_returns_202(client, db_session):
    """Trigger agent on a valid ticket — should return 202 immediately."""
    from unittest.mock import AsyncMock, patch

    headers = await _make_authed_client(client, db_session)
    create_resp = await client.post(
        "/api/v1/tickets",
        json={"subject": "Tech error", "body": "App crashes on startup.", "customer_email": "t@u.com"},
        headers=headers,
    )
    ticket_id = create_resp.json()["id"]

    # Trigger agent run — job is enqueued to the DB, not executed immediately
    resp = await client.post(
        f"/api/v1/tickets/{ticket_id}/agent/runs",
        headers=headers,
    )
    assert resp.status_code == 202, resp.text
    data = resp.json()
    assert data["status"] == "QUEUED"
    assert data["ticket_id"] == ticket_id


@pytest.mark.asyncio
async def test_submit_review_requires_pending_review_state(client, db_session):
    """Trying to review an OPEN ticket should return 400."""
    from models.draft import TicketDraft

    headers = await _make_authed_client(client, db_session)
    create_resp = await client.post(
        "/api/v1/tickets",
        json={"subject": "Review test", "body": "body", "customer_email": "r@s.com"},
        headers=headers,
    )
    ticket_id = create_resp.json()["id"]

    # Create a draft belonging to this ticket so draft_id lookup doesn't 404 first
    draft = TicketDraft(
        id=str(uuid.uuid4()),
        ticket_id=ticket_id,
        run_id=str(uuid.uuid4()),
        content="Test content",
        citations="[]",
        char_count=12,
        draft_type="template",
    )
    db_session.add(draft)
    await db_session.flush()

    resp = await client.post(
        f"/api/v1/tickets/{ticket_id}/reviews",
        json={
            "action": "approve",
            "draft_id": draft.id,
            "version": 1,
        },
        headers=headers,
    )
    # Ticket is OPEN — not PENDING_REVIEW or AUTO_DRAFT
    assert resp.status_code == 400
