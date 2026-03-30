"""
Tests for the health endpoint — no auth required.
These must pass even before Phase 2 business logic is implemented.
"""
import pytest


@pytest.mark.asyncio
async def test_health_returns_200(client):
    response = await client.get("/health")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_health_body(client):
    response = await client.get("/health")
    data = response.json()
    assert data["status"] == "ok"
    assert "version" in data


@pytest.mark.asyncio
async def test_health_no_auth_needed(client):
    """Health must be accessible without X-API-Key."""
    response = await client.get("/health")
    assert response.status_code != 401
