"""Unit tests for KnowledgeService and helper functions — Phase 3."""
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from services.knowledge_service import _chunk_text


class TestChunkText:
    def test_splits_on_paragraphs(self):
        text = "Para one.\n\nPara two.\n\nPara three."
        chunks = _chunk_text(text, chunk_size=50, overlap=0)
        assert len(chunks) >= 1
        assert all(len(c) > 0 for c in chunks)

    def test_handles_single_paragraph(self):
        text = "A" * 100
        chunks = _chunk_text(text, chunk_size=50, overlap=10)
        assert len(chunks) >= 1

    def test_empty_string_returns_empty(self):
        # Pure-whitespace text after stripping → no meaningful chunks
        chunks = _chunk_text("   \n  \n  ", chunk_size=100)
        assert all(not c.strip() for c in chunks) or chunks == []

    def test_long_text_is_chunked(self):
        # 3000 chars → should produce multiple chunks of ~800 chars
        text = "\n\n".join([f"Paragraph {i}: " + "word " * 50 for i in range(10)])
        chunks = _chunk_text(text, chunk_size=800, overlap=100)
        assert len(chunks) > 1
        assert all(len(c) <= 900 for c in chunks)  # tolerance for overlap


@pytest.mark.asyncio
async def test_create_source_valid_domain(db_session):
    from services.knowledge_service import KnowledgeService

    svc = KnowledgeService(db_session)
    source = await svc.create_source(name="Billing FAQ", domain="billing")
    assert source.id
    assert source.domain == "billing"
    assert source.name == "Billing FAQ"
    assert source.is_active is True


@pytest.mark.asyncio
async def test_create_source_invalid_domain_raises_422(db_session):
    from fastapi import HTTPException
    from services.knowledge_service import KnowledgeService

    svc = KnowledgeService(db_session)
    with pytest.raises(HTTPException) as exc_info:
        await svc.create_source(name="Foo", domain="unknown_domain")
    assert exc_info.value.status_code == 422


@pytest.mark.asyncio
async def test_ingest_document_idempotent(db_session):
    """Uploading the same content twice enqueues only one job (idempotent)."""
    from unittest.mock import AsyncMock, patch
    from services.knowledge_service import KnowledgeService

    svc = KnowledgeService(db_session)
    source = await svc.create_source(name="KB", domain="technical")

    doc1 = await svc.ingest_document(
        source_id=source.id,
        title="Doc A",
        content="This is the document content. " * 10,
    )
    doc2 = await svc.ingest_document(
        source_id=source.id,
        title="Doc A duplicate",
        content="This is the document content. " * 10,
    )

    assert doc1.id == doc2.id

    # Verify only one job row was written (idempotency_key deduplication)
    from sqlalchemy import select
    from models.job import Job

    rows = (await db_session.execute(
        select(Job).where(Job.idempotency_key == f"ingest:{doc1.id}")
    )).scalars().all()
    assert len(rows) == 1, "Duplicate ingest should not create a second job row"


@pytest.mark.asyncio
async def test_list_sources_returns_created(db_session):
    from services.knowledge_service import KnowledgeService

    svc = KnowledgeService(db_session)
    await svc.create_source(name="Shipping KB", domain="shipping")
    await svc.create_source(name="Billing KB", domain="billing")

    sources = await svc.list_sources()
    assert len(sources) >= 2
    domains = {s.domain for s in sources}
    assert "billing" in domains
    assert "shipping" in domains


@pytest.mark.asyncio
async def test_get_source_not_found_raises_404(db_session):
    from fastapi import HTTPException
    from services.knowledge_service import KnowledgeService

    svc = KnowledgeService(db_session)
    with pytest.raises(HTTPException) as exc_info:
        await svc.get_source(str(uuid.uuid4()))
    assert exc_info.value.status_code == 404
