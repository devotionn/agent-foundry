"""
API tests for chat session and message endpoints.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_create_session(client):
    response = await client.post(
        "/api/v1/chat/sessions",
        json={"knowledge_base_id": "default", "title": "My Test Session"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["knowledge_base_id"] == "default"
    assert data["title"] == "My Test Session"
    assert "id" in data


@pytest.mark.asyncio
async def test_list_sessions_empty(client):
    response = await client.get("/api/v1/chat/sessions", params={"knowledge_base_id": "default"})
    assert response.status_code == 200
    assert response.json()["total"] == 0


@pytest.mark.asyncio
async def test_get_nonexistent_session_returns_404(client):
    response = await client.get("/api/v1/chat/sessions/nonexistent-id")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_delete_session(client):
    create_resp = await client.post(
        "/api/v1/chat/sessions",
        json={"knowledge_base_id": "default", "title": "To Delete"},
    )
    session_id = create_resp.json()["id"]

    delete_resp = await client.delete(f"/api/v1/chat/sessions/{session_id}")
    assert delete_resp.status_code == 200

    get_resp = await client.get(f"/api/v1/chat/sessions/{session_id}")
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_send_message(client):
    # Create a session first
    create_resp = await client.post(
        "/api/v1/chat/sessions",
        json={"knowledge_base_id": "default", "title": "Chat Test"},
    )
    session_id = create_resp.json()["id"]

    # Mock the entire RAG workflow call
    from db.models import ChatMessage
    from datetime import datetime, timezone

    def _make_mock_msg(role: str, content: str, session_id: str) -> MagicMock:
        msg = MagicMock(spec=ChatMessage)
        msg.id = f"mock-{role}-id"
        msg.session_id = session_id
        msg.role = role
        msg.content = content
        msg.citations = []
        msg.is_grounded = True
        msg.latency_ms = 100
        msg.created_at = datetime.now(timezone.utc)
        return msg

    user_msg = _make_mock_msg("user", "What is this document about?", session_id)
    assistant_msg = _make_mock_msg("assistant", "This document is about AI testing.", session_id)

    with patch(
        "api.v1.chat.answer_query",
        new_callable=AsyncMock,
        return_value=(user_msg, assistant_msg),
    ):
        response = await client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={"content": "What is this document about?"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["user_message"]["role"] == "user"
    assert data["assistant_message"]["role"] == "assistant"
    assert "content" in data["assistant_message"]


@pytest.mark.asyncio
async def test_send_empty_message_rejected(client):
    create_resp = await client.post(
        "/api/v1/chat/sessions",
        json={"knowledge_base_id": "default", "title": "Validation Test"},
    )
    session_id = create_resp.json()["id"]

    response = await client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        json={"content": ""},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_send_message_to_nonexistent_session(client):
    response = await client.post(
        "/api/v1/chat/sessions/nonexistent-session-id/messages",
        json={"content": "Hello?"},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_send_message_oversized_content_rejected(client):
    from core.config import settings
    create_resp = await client.post(
        "/api/v1/chat/sessions",
        json={"knowledge_base_id": "default", "title": "Oversize Test"},
    )
    session_id = create_resp.json()["id"]

    long_content = "x" * (settings.MAX_QUERY_LENGTH + 1)
    response = await client.post(
        f"/api/v1/chat/sessions/{session_id}/messages",
        json={"content": long_content},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_list_sessions_after_create(client):
    await client.post(
        "/api/v1/chat/sessions",
        json={"knowledge_base_id": "default", "title": "Session 1"},
    )
    await client.post(
        "/api/v1/chat/sessions",
        json={"knowledge_base_id": "default", "title": "Session 2"},
    )

    response = await client.get("/api/v1/chat/sessions", params={"knowledge_base_id": "default"})
    assert response.status_code == 200
    assert response.json()["total"] == 2


@pytest.mark.asyncio
async def test_get_session_includes_messages(client):
    create_resp = await client.post(
        "/api/v1/chat/sessions",
        json={"knowledge_base_id": "default", "title": "Msg History"},
    )
    session_id = create_resp.json()["id"]

    # Send a message so history is populated
    from db.models import ChatMessage
    from datetime import datetime, timezone

    def _mock_msg(role, content):
        msg = MagicMock(spec=ChatMessage)
        msg.id = f"mock-{role}"
        msg.session_id = session_id
        msg.role = role
        msg.content = content
        msg.citations = []
        msg.is_grounded = True
        msg.latency_ms = 50
        msg.created_at = datetime.now(timezone.utc)
        return msg

    with patch("api.v1.chat.answer_query", new_callable=AsyncMock,
               return_value=(_mock_msg("user", "q"), _mock_msg("assistant", "a"))):
        await client.post(
            f"/api/v1/chat/sessions/{session_id}/messages",
            json={"content": "What does the document say?"},
        )

    get_resp = await client.get(f"/api/v1/chat/sessions/{session_id}")
    assert get_resp.status_code == 200
    data = get_resp.json()
    assert data["id"] == session_id
    assert isinstance(data["messages"], list)


@pytest.mark.asyncio
async def test_sessions_scoped_by_knowledge_base_id(client):
    await client.post("/api/v1/chat/sessions", json={"knowledge_base_id": "kb-x", "title": "X"})
    await client.post("/api/v1/chat/sessions", json={"knowledge_base_id": "kb-y", "title": "Y"})

    resp_x = await client.get("/api/v1/chat/sessions", params={"knowledge_base_id": "kb-x"})
    resp_y = await client.get("/api/v1/chat/sessions", params={"knowledge_base_id": "kb-y"})
    assert resp_x.json()["total"] == 1
    assert resp_y.json()["total"] == 1
