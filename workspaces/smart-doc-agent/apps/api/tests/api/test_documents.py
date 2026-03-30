"""
API tests for document upload, list, get, delete endpoints.

External calls (embeddings, vector store) are mocked at conftest level.
"""

from __future__ import annotations

import io
from unittest.mock import AsyncMock, patch

import pytest


@pytest.mark.asyncio
async def test_upload_txt_document(client, sample_txt_bytes):
    with patch("services.document_service._ingest_document", new_callable=AsyncMock):
        response = await client.post(
            "/api/v1/documents/upload",
            files={"file": ("test.txt", io.BytesIO(sample_txt_bytes), "text/plain")},
            params={"knowledge_base_id": "default"},
        )
    assert response.status_code == 201
    data = response.json()
    assert data["data"]["filename"] == "test.txt"
    assert data["data"]["status"] == "pending"
    assert "id" in data["data"]


@pytest.mark.asyncio
async def test_upload_rejects_exe_file(client):
    response = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("evil.exe", io.BytesIO(b"MZ\x90\x00"), "application/octet-stream")},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_upload_rejects_oversized_file(client):
    # Create a file larger than MAX_UPLOAD_SIZE_BYTES
    big_content = b"x" * (11 * 1024 * 1024)  # 11 MB
    response = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("big.txt", io.BytesIO(big_content), "text/plain")},
    )
    assert response.status_code == 413


@pytest.mark.asyncio
async def test_list_documents_empty(client):
    response = await client.get("/api/v1/documents")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 0
    assert data["data"] == []


@pytest.mark.asyncio
async def test_list_documents_after_upload(client, sample_txt_bytes):
    with patch("services.document_service._ingest_document", new_callable=AsyncMock):
        await client.post(
            "/api/v1/documents/upload",
            files={"file": ("sample.txt", io.BytesIO(sample_txt_bytes), "text/plain")},
        )

    response = await client.get("/api/v1/documents")
    assert response.status_code == 200
    assert response.json()["total"] == 1


@pytest.mark.asyncio
async def test_get_nonexistent_document_returns_404(client):
    response = await client.get("/api/v1/documents/nonexistent-id")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_delete_document(client, sample_txt_bytes):
    with patch("services.document_service._ingest_document", new_callable=AsyncMock):
        upload_response = await client.post(
            "/api/v1/documents/upload",
            files={"file": ("del.txt", io.BytesIO(sample_txt_bytes), "text/plain")},
        )
    doc_id = upload_response.json()["data"]["id"]

    with patch("rag.vectorstore.ChromaVectorStore.delete_by_doc_id", new_callable=AsyncMock, return_value=0):
        delete_response = await client.delete(f"/api/v1/documents/{doc_id}")
    assert delete_response.status_code == 200

    # Should now be gone
    get_response = await client.get(f"/api/v1/documents/{doc_id}")
    assert get_response.status_code == 404


@pytest.mark.asyncio
async def test_upload_pdf_document(client, sample_pdf_bytes):
    with patch("services.document_service._ingest_document", new_callable=AsyncMock):
        response = await client.post(
            "/api/v1/documents/upload",
            files={"file": ("report.pdf", io.BytesIO(sample_pdf_bytes), "application/pdf")},
            params={"knowledge_base_id": "default"},
        )
    assert response.status_code == 201
    data = response.json()
    assert data["data"]["filename"] == "report.pdf"
    assert data["data"]["status"] == "pending"


@pytest.mark.asyncio
async def test_upload_markdown_document(client):
    content = b"# Title\n\nSome markdown **content** here.\n"
    with patch("services.document_service._ingest_document", new_callable=AsyncMock):
        response = await client.post(
            "/api/v1/documents/upload",
            files={"file": ("notes.md", io.BytesIO(content), "text/markdown")},
        )
    assert response.status_code == 201
    assert response.json()["data"]["filename"] == "notes.md"


@pytest.mark.asyncio
async def test_get_existing_document(client, sample_txt_bytes):
    with patch("services.document_service._ingest_document", new_callable=AsyncMock):
        upload_resp = await client.post(
            "/api/v1/documents/upload",
            files={"file": ("fetch.txt", io.BytesIO(sample_txt_bytes), "text/plain")},
        )
    doc_id = upload_resp.json()["data"]["id"]

    get_resp = await client.get(f"/api/v1/documents/{doc_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == doc_id
    assert get_resp.json()["filename"] == "fetch.txt"


@pytest.mark.asyncio
async def test_list_documents_scoped_by_knowledge_base_id(client, sample_txt_bytes):
    with patch("services.document_service._ingest_document", new_callable=AsyncMock):
        await client.post(
            "/api/v1/documents/upload",
            files={"file": ("kb_a.txt", io.BytesIO(sample_txt_bytes), "text/plain")},
            params={"knowledge_base_id": "kb-a"},
        )
        await client.post(
            "/api/v1/documents/upload",
            files={"file": ("kb_b.txt", io.BytesIO(sample_txt_bytes), "text/plain")},
            params={"knowledge_base_id": "kb-b"},
        )

    resp_a = await client.get("/api/v1/documents", params={"knowledge_base_id": "kb-a"})
    resp_b = await client.get("/api/v1/documents", params={"knowledge_base_id": "kb-b"})
    assert resp_a.json()["total"] == 1
    assert resp_b.json()["total"] == 1


@pytest.mark.asyncio
async def test_delete_nonexistent_document_returns_404(client):
    with patch("rag.vectorstore.ChromaVectorStore.delete_by_doc_id", new_callable=AsyncMock, return_value=0):
        response = await client.delete("/api/v1/documents/does-not-exist")
    assert response.status_code == 404
