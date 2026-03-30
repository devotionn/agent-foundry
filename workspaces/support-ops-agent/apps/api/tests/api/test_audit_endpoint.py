"""API tests for GET /audit."""
import pytest


@pytest.mark.asyncio
async def test_audit_requires_auth(client):
    resp = await client.get("/api/v1/audit")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_audit_operator_forbidden(client, operator_headers):
    resp = await client.get("/api/v1/audit", headers=operator_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_audit_manager_allowed(client, manager_headers):
    resp = await client.get("/api/v1/audit", headers=manager_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert "total" in data
    assert data["offset"] == 0


@pytest.mark.asyncio
async def test_audit_returns_events_after_ticket_create(client, manager_headers, operator_headers):
    # Create a ticket (writes TICKET_CREATED audit event)
    resp = await client.post(
        "/api/v1/tickets",
        json={"subject": "Audit test", "body": "Testing audit log", "customer_email": "a@b.com"},
        headers=operator_headers,
    )
    assert resp.status_code == 201
    ticket_id = resp.json()["id"]

    # Check audit event visible
    audit_resp = await client.get(
        f"/api/v1/audit?ticket_id={ticket_id}",
        headers=manager_headers,
    )
    assert audit_resp.status_code == 200
    data = audit_resp.json()
    assert data["total"] >= 1
    actions = [e["action"] for e in data["items"]]
    assert "TICKET_CREATED" in actions


@pytest.mark.asyncio
async def test_audit_filter_by_action(client, manager_headers, operator_headers):
    await client.post(
        "/api/v1/tickets",
        json={"subject": "Filter test", "body": "Filter body", "customer_email": "x@y.com"},
        headers=operator_headers,
    )
    resp = await client.get(
        "/api/v1/audit?action=TICKET_CREATED",
        headers=manager_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    for ev in data["items"]:
        assert ev["action"] == "TICKET_CREATED"


@pytest.mark.asyncio
async def test_audit_pagination(client, manager_headers, operator_headers):
    # Create 3 tickets
    for i in range(3):
        await client.post(
            "/api/v1/tickets",
            json={"subject": f"Ticket {i}", "body": "Body", "customer_email": f"u{i}@test.com"},
            headers=operator_headers,
        )

    resp = await client.get("/api/v1/audit?limit=2&offset=0", headers=manager_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["items"]) <= 2
    assert data["limit"] == 2
