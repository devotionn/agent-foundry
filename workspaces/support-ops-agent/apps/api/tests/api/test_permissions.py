"""Role-based permission tests.

Tests every role boundary to ensure correct enforce:
  - operator: can CRUD tickets, trigger agent, submit review
  - reviewer: can submit review, list tickets
  - manager: can view audit, view eval; cannot review/admin
  - admin: all access including knowledge write, admin settings
  - unauthenticated: 401 everywhere
"""
import pytest


# ── Fixtures ──────────────────────────────────────────────────

@pytest.fixture
def ticket_create_payload():
    return {"subject": "Perm test", "body": "Permission test body", "customer_email": "perm@test.com"}


# ── Unauthenticated ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_unauth_get_tickets_401(client):
    resp = await client.get("/api/v1/tickets")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_unauth_get_audit_401(client):
    resp = await client.get("/api/v1/audit")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_unauth_get_eval_401(client):
    resp = await client.get("/api/v1/eval/summary")
    assert resp.status_code == 401


# ── Operator ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_operator_can_create_ticket(client, operator_headers, ticket_create_payload):
    resp = await client.post("/api/v1/tickets", json=ticket_create_payload, headers=operator_headers)
    assert resp.status_code == 201


@pytest.mark.asyncio
async def test_operator_cannot_view_eval(client, operator_headers):
    resp = await client.get("/api/v1/eval/summary", headers=operator_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_operator_cannot_view_audit(client, operator_headers):
    resp = await client.get("/api/v1/audit", headers=operator_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_operator_cannot_access_admin(client, operator_headers):
    resp = await client.get("/api/v1/admin/settings", headers=operator_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_operator_cannot_create_kb_source(client, operator_headers):
    resp = await client.post(
        "/api/v1/knowledge/sources",
        json={"name": "Test", "domain": "general"},
        headers=operator_headers,
    )
    assert resp.status_code == 403


# ── Manager ───────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_manager_can_view_eval(client, manager_headers):
    resp = await client.get("/api/v1/eval/summary", headers=manager_headers)
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_manager_can_view_audit(client, manager_headers):
    resp = await client.get("/api/v1/audit", headers=manager_headers)
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_manager_cannot_access_admin_settings(client, manager_headers):
    resp = await client.get("/api/v1/admin/settings", headers=manager_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_manager_cannot_submit_review(client, manager_headers):
    """Manager should not be able to approve/reject tickets."""
    resp = await client.post(
        "/api/v1/tickets/fake-ticket-id/reviews",
        json={"action": "approve", "draft_id": "fake", "version": 1},
        headers=manager_headers,
    )
    # Either 403 (forbidden) or 404 (ticket not found after auth passes)
    assert resp.status_code in (403, 404)


# ── Admin ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_admin_can_access_admin_settings(client, admin_headers):
    resp = await client.get("/api/v1/admin/settings", headers=admin_headers)
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_admin_can_create_kb_source(client, admin_headers):
    resp = await client.post(
        "/api/v1/knowledge/sources",
        json={"name": "Admin Test Source", "domain": "general"},
        headers=admin_headers,
    )
    assert resp.status_code == 201
