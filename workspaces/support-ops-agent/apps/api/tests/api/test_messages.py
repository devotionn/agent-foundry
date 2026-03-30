"""
Tests for the messages endpoint:
  - sender/source are always derived server-side, never trusted from client
  - extra payload fields (sender, source) are rejected with 422
  - 401 is returned when no API key is supplied
  - 401 is returned for an invalid/unknown API key
"""
from __future__ import annotations

import hashlib
import uuid

import pytest


def _sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


async def _create_operator(db_session) -> tuple[str, str]:
    """Create an operator user.  Returns (user_id, raw_api_key)."""
    from models.user import User

    raw_key = f"op-msg-{uuid.uuid4().hex[:10]}"
    user = User(
        id=str(uuid.uuid4()),
        email=f"op_{uuid.uuid4().hex[:6]}@test.com",
        display_name="Test Operator",
        role="operator",
        api_key_hash=_sha256(raw_key),
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    return user.id, raw_key


async def _create_ticket(client, headers: dict) -> str:
    """Create a ticket via the API and return its ID."""
    resp = await client.post(
        "/api/v1/tickets",
        json={
            "subject": "Message test ticket",
            "body": "Please help with my billing issue.",
            "customer_email": "cust@test.com",
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


# ── sender/source enforcement ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_sender_is_derived_from_auth_not_client(client, db_session):
    """sender in the response must be the server-assigned actor label, not
    anything the client submitted."""
    _, raw_key = await _create_operator(db_session)
    headers = {"X-API-Key": raw_key}
    ticket_id = await _create_ticket(client, headers)

    resp = await client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        json={"body": "Operator note here", "direction": "inbound"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()

    # ── sender must be 'role:prefix' format, not anything client sent ──
    assert ":" in data["sender"], (
        f"Expected 'role:key_prefix' sender format, got: {data['sender']!r}"
    )
    assert data["sender"].startswith("operator:"), (
        f"Expected sender to start with 'operator:', got: {data['sender']!r}"
    )


@pytest.mark.asyncio
async def test_source_is_operator_note_for_inbound_without_draft(client, db_session):
    """Inbound message without a draft_id must have source='operator_note'."""
    _, raw_key = await _create_operator(db_session)
    headers = {"X-API-Key": raw_key}
    ticket_id = await _create_ticket(client, headers)

    resp = await client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        json={"body": "Internal note from operator", "direction": "inbound"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["source"] == "operator_note"


@pytest.mark.asyncio
async def test_source_is_approved_draft_for_outbound_with_draft_id(client, db_session):
    """Outbound message with a draft_id must have source='approved_draft'."""
    _, raw_key = await _create_operator(db_session)
    headers = {"X-API-Key": raw_key}
    ticket_id = await _create_ticket(client, headers)

    fake_draft_id = str(uuid.uuid4())
    resp = await client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        json={
            "body": "Reply approved by operator",
            "direction": "outbound",
            "draft_id": fake_draft_id,
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["source"] == "approved_draft"


@pytest.mark.asyncio
async def test_source_is_api_for_outbound_without_draft_id(client, db_session):
    """Outbound message without a draft_id must have source='api'."""
    _, raw_key = await _create_operator(db_session)
    headers = {"X-API-Key": raw_key}
    ticket_id = await _create_ticket(client, headers)

    resp = await client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        json={"body": "Manual outbound reply", "direction": "outbound"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["source"] == "api"


@pytest.mark.asyncio
async def test_extra_sender_field_returns_422(client, db_session):
    """Sending 'sender' in the payload must be rejected (schema extra='forbid')."""
    _, raw_key = await _create_operator(db_session)
    headers = {"X-API-Key": raw_key}
    ticket_id = await _create_ticket(client, headers)

    resp = await client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        json={
            "body": "Forge attempt",
            "direction": "inbound",
            "sender": "hacker:injected",  # must be rejected
        },
        headers=headers,
    )
    assert resp.status_code == 422, (
        f"Expected 422 for extra 'sender' field, got {resp.status_code}: {resp.text}"
    )


@pytest.mark.asyncio
async def test_extra_source_field_returns_422(client, db_session):
    """Sending 'source' in the payload must be rejected (schema extra='forbid')."""
    _, raw_key = await _create_operator(db_session)
    headers = {"X-API-Key": raw_key}
    ticket_id = await _create_ticket(client, headers)

    resp = await client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        json={
            "body": "Another forge",
            "direction": "outbound",
            "source": "approved_draft",  # must be rejected
        },
        headers=headers,
    )
    assert resp.status_code == 422, (
        f"Expected 422 for extra 'source' field, got {resp.status_code}: {resp.text}"
    )


# ── Auth enforcement on messages endpoints ────────────────────────────────────

@pytest.mark.asyncio
async def test_post_message_without_auth_returns_401(client, db_session):
    """POST /messages without X-API-Key must return 401."""
    _, raw_key = await _create_operator(db_session)
    ticket_id = await _create_ticket(client, {"X-API-Key": raw_key})

    resp = await client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        json={"body": "No auth", "direction": "inbound"},
        # No X-API-Key header
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_post_message_with_invalid_key_returns_401(client, db_session):
    """POST /messages with a bad API key must return 401."""
    _, raw_key = await _create_operator(db_session)
    ticket_id = await _create_ticket(client, {"X-API-Key": raw_key})

    resp = await client.post(
        f"/api/v1/tickets/{ticket_id}/messages",
        json={"body": "Bad key", "direction": "inbound"},
        headers={"X-API-Key": "totally-invalid-key-xyz"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_list_messages_without_auth_returns_401(client, db_session):
    """GET /messages without X-API-Key must return 401."""
    _, raw_key = await _create_operator(db_session)
    ticket_id = await _create_ticket(client, {"X-API-Key": raw_key})

    resp = await client.get(f"/api/v1/tickets/{ticket_id}/messages")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_list_messages_with_invalid_key_returns_401(client, db_session):
    """GET /messages with a bad API key must return 401."""
    _, raw_key = await _create_operator(db_session)
    ticket_id = await _create_ticket(client, {"X-API-Key": raw_key})

    resp = await client.get(
        f"/api/v1/tickets/{ticket_id}/messages",
        headers={"X-API-Key": "bad-key-xyz"},
    )
    assert resp.status_code == 401
