"""Failure-path and error handling tests."""
import pytest


@pytest.mark.asyncio
async def test_get_nonexistent_ticket_returns_404(client, operator_headers):
    resp = await client.get("/api/v1/tickets/nonexistent-id", headers=operator_headers)
    assert resp.status_code == 404
    data = resp.json()
    # Should return structured error, not raw Python exception
    assert "detail" in data


@pytest.mark.asyncio
async def test_create_ticket_missing_body_returns_422(client, operator_headers):
    resp = await client.post(
        "/api/v1/tickets",
        json={"subject": "Missing body"},  # missing required fields
        headers=operator_headers,
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_review_nonexistent_ticket_returns_404(client, operator_headers):
    resp = await client.post(
        "/api/v1/tickets/nonexistent-id/reviews",
        json={"action": "approve", "draft_id": "fake-draft", "version": 1},
        headers=operator_headers,
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_invalid_api_key_returns_401(client):
    resp = await client.get(
        "/api/v1/tickets",
        headers={"X-API-Key": "definitely-not-a-real-key"},
    )
    assert resp.status_code == 401
    data = resp.json()
    assert data["detail"]["error"] == "UNAUTHORIZED"


@pytest.mark.asyncio
async def test_knowledge_search_empty_query_422(client, operator_headers):
    """Empty query string should return validation error."""
    resp = await client.post(
        "/api/v1/knowledge/search",
        json={"query": ""},
        headers=operator_headers,
    )
    # Should be 422 for empty query
    assert resp.status_code in (422, 400)
