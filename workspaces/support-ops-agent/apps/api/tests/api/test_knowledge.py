"""API tests for knowledge source + document management — Phase 3."""
import hashlib
import uuid
from unittest.mock import AsyncMock, patch

import pytest


def _sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


async def _admin_headers(client, db_session):
    from models.user import User
    raw_key = f"admin-key-{uuid.uuid4()}"
    user = User(
        id=str(uuid.uuid4()),
        email=f"admin_{uuid.uuid4().hex[:6]}@test.com",
        display_name="Test Admin",
        role="admin",
        api_key_hash=_sha256(raw_key),
    )
    db_session.add(user)
    await db_session.flush()
    return {"X-API-Key": raw_key}


async def _operator_headers(client, db_session):
    from models.user import User
    raw_key = f"op-key-{uuid.uuid4()}"
    user = User(
        id=str(uuid.uuid4()),
        email=f"op_{uuid.uuid4().hex[:6]}@test.com",
        display_name="Test Operator",
        role="operator",
        api_key_hash=_sha256(raw_key),
    )
    db_session.add(user)
    await db_session.flush()
    return {"X-API-Key": raw_key}


@pytest.mark.asyncio
async def test_list_sources_empty_initially(client, db_session):
    headers = await _operator_headers(client, db_session)
    resp = await client.get("/api/v1/knowledge/sources", headers=headers)
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_create_source_requires_admin(client, db_session):
    headers = await _operator_headers(client, db_session)
    resp = await client.post(
        "/api/v1/knowledge/sources",
        json={"name": "Billing FAQ", "domain": "billing"},
        headers=headers,
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_create_source_returns_201(client, db_session):
    headers = await _admin_headers(client, db_session)
    resp = await client.post(
        "/api/v1/knowledge/sources",
        json={"name": "Technical KB", "domain": "technical", "description": "Tech articles"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["name"] == "Technical KB"
    assert data["domain"] == "technical"
    assert "id" in data


@pytest.mark.asyncio
async def test_create_source_invalid_domain_returns_422(client, db_session):
    headers = await _admin_headers(client, db_session)
    resp = await client.post(
        "/api/v1/knowledge/sources",
        json={"name": "Bad Domain", "domain": "unknown"},
        headers=headers,
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_list_sources_after_create(client, db_session):
    headers = await _admin_headers(client, db_session)
    await client.post(
        "/api/v1/knowledge/sources",
        json={"name": "Account KB", "domain": "account"},
        headers=headers,
    )
    resp = await client.get("/api/v1/knowledge/sources", headers=headers)
    assert resp.status_code == 200
    items = resp.json()
    assert any(s["domain"] == "account" for s in items)


@pytest.mark.asyncio
async def test_ingest_document_returns_202(client, db_session):
    headers = await _admin_headers(client, db_session)

    # Create source first
    src_resp = await client.post(
        "/api/v1/knowledge/sources",
        json={"name": "Billing FAQ", "domain": "billing"},
        headers=headers,
    )
    source_id = src_resp.json()["id"]

    # Ingest a document (job is enqueued but not executed in this HTTP test)
    resp = await client.post(
        f"/api/v1/knowledge/sources/{source_id}/documents",
        json={
            "title": "Refund Policy",
            "content": "Full refund is available within 30 days of purchase. " * 10,
        },
        headers=headers,
    )
    assert resp.status_code == 202, resp.text
    data = resp.json()
    assert data["title"] == "Refund Policy"
    assert data["status"] == "PENDING"


@pytest.mark.asyncio
async def test_ingest_document_idempotent_returns_existing(client, db_session):
    """Same content hash → same document returned without duplication."""
    headers = await _admin_headers(client, db_session)
    src_resp = await client.post(
        "/api/v1/knowledge/sources",
        json={"name": "Ship KB", "domain": "shipping"},
        headers=headers,
    )
    source_id = src_resp.json()["id"]
    content = "Shipping policy: orders ship within 3 business days. " * 5

    r1 = await client.post(
        f"/api/v1/knowledge/sources/{source_id}/documents",
        json={"title": "Shipping Policy v1", "content": content},
        headers=headers,
    )
    r2 = await client.post(
        f"/api/v1/knowledge/sources/{source_id}/documents",
        json={"title": "Shipping Policy v2", "content": content},
        headers=headers,
    )

    assert r1.json()["id"] == r2.json()["id"]


@pytest.mark.asyncio
async def test_search_kb_empty_returns_empty(client, db_session):
    headers = await _operator_headers(client, db_session)
    with patch("retrieval.search.search_kb", new=AsyncMock(return_value=[])):
        resp = await client.post(
            "/api/v1/knowledge/search",
            json={"query": "refund policy", "n_results": 5},
            headers=headers,
        )
    assert resp.status_code == 200
    assert resp.json() == []
