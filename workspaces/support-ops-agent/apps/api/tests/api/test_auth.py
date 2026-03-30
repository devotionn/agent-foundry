"""
Tests for auth and role enforcement — scaffold-level.
"""
import pytest


@pytest.mark.asyncio
async def test_tickets_requires_auth(client):
    """GET /tickets without API key must return 401."""
    response = await client.get("/api/v1/tickets")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_tickets_invalid_key_returns_401(client):
    response = await client.get(
        "/api/v1/tickets",
        headers={"X-API-Key": "invalid-key-xyz"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_admin_route_requires_admin_role(client, db_session):
    """PATCH /admin/settings must reject non-admin keys."""
    from models.user import User
    from auth import _hash_key

    # Create an operator user
    operator = User(
        id="op-test-001",
        email="op@test.com",
        display_name="Test Operator",
        role="operator",
        api_key_hash=_hash_key("op-test-key-001"),
        is_active=True,
    )
    db_session.add(operator)
    await db_session.commit()

    response = await client.patch(
        "/api/v1/admin/settings",
        headers={"X-API-Key": "op-test-key-001"},
        json={},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_403_error_format(client, db_session):
    """403 response must include error code and message fields."""
    from models.user import User
    from auth import _hash_key

    operator = User(
        id="op-test-002",
        email="op2@test.com",
        display_name="Test Operator 2",
        role="operator",
        api_key_hash=_hash_key("op-test-key-002"),
        is_active=True,
    )
    db_session.add(operator)
    await db_session.commit()

    response = await client.patch(
        "/api/v1/admin/settings",
        headers={"X-API-Key": "op-test-key-002"},
        json={},
    )
    body = response.json()
    assert "error" in body["detail"]
    assert "message" in body["detail"]
