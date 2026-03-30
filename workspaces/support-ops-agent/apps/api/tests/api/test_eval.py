"""API tests for /eval/summary and /admin/settings."""
import pytest
import pytest_asyncio


@pytest.mark.asyncio
async def test_eval_summary_requires_auth(client):
    resp = await client.get("/api/v1/eval/summary")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_eval_summary_operator_forbidden(client, operator_headers):
    resp = await client.get("/api/v1/eval/summary", headers=operator_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_eval_summary_manager_allowed(client, manager_headers):
    resp = await client.get("/api/v1/eval/summary", headers=manager_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "total" in data
    assert "hitl_rate" in data
    assert data["total"] == 0   # no runs yet


@pytest.mark.asyncio
async def test_admin_settings_get_requires_admin(client, manager_headers):
    resp = await client.get("/api/v1/admin/settings", headers=manager_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_admin_settings_get_returns_config(client, admin_headers):
    resp = await client.get("/api/v1/admin/settings", headers=admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "hitl_confidence_threshold" in data
    assert "llm_model" in data


@pytest.mark.asyncio
async def test_admin_settings_patch_updates_threshold(client, admin_headers):
    resp = await client.patch(
        "/api/v1/admin/settings",
        json={"hitl_confidence_threshold": 0.9},
        headers=admin_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["updated"]["hitl_confidence_threshold"] == 0.9


@pytest.mark.asyncio
async def test_admin_settings_patch_invalid_threshold(client, admin_headers):
    resp = await client.patch(
        "/api/v1/admin/settings",
        json={"hitl_confidence_threshold": 1.5},
        headers=admin_headers,
    )
    assert resp.status_code == 422
