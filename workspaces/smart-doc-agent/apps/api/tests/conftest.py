"""
Test fixtures shared across all test modules.

Uses an in-memory SQLite database and a mocked embedding provider so
tests run without external API keys or ChromaDB on disk.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# ── Make the api source tree importable ───────────────────────────────────────
API_ROOT = Path(__file__).resolve().parent.parent
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

# ── Patch ChromaDB before any app module imports it ───────────────────────────
# Use module-level patch so the mock is in place before FastAPI builds routes.
_mock_chroma_client = MagicMock()
_mock_collection = MagicMock()
_mock_collection.count.return_value = 10
_mock_collection.query.return_value = {
    "documents": [["Sample document text about AI."]],
    "metadatas": [[{
        "doc_id": "test-doc-id",
        "filename": "test.pdf",
        "chunk_index": 0,
        "char_offset": 0,
        "knowledge_base_id": "default",
    }]],
    "distances": [[0.1]],
}
_mock_chroma_client.get_or_create_collection.return_value = _mock_collection


@pytest.fixture(scope="session", autouse=True)
def patch_chromadb():
    with patch("chromadb.PersistentClient", return_value=_mock_chroma_client):
        yield


# ── In-memory SQLite for tests ─────────────────────────────────────────────────
TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture(scope="function")
async def db_engine():
    from db.base import Base
    import db.models  # ensure models are registered  # noqa: F401

    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(db_engine):
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with factory() as session:
        yield session


# ── FastAPI test client ────────────────────────────────────────────────────────
@pytest_asyncio.fixture(scope="function")
async def client(db_session):
    """HTTP client wired to an in-memory DB and mocked embeddings."""
    from db.base import get_session
    from main import app

    # Override DB dependency
    async def _override_get_session():
        yield db_session

    app.dependency_overrides[get_session] = _override_get_session

    # Mock embedding provider to avoid real API calls
    mock_provider = MagicMock()
    mock_provider.embed_texts = AsyncMock(return_value=[[0.1] * 16])
    mock_provider.embed_query = AsyncMock(return_value=[0.1] * 16)

    with patch("rag.embeddings._provider", mock_provider):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac

    app.dependency_overrides.clear()


# ── Sample file bytes ──────────────────────────────────────────────────────────
@pytest.fixture
def sample_txt_bytes() -> bytes:
    return b"This is a sample text document for testing. It contains enough text to form chunks."


@pytest.fixture
def sample_pdf_bytes() -> bytes:
    """Minimal valid PDF (1 page, extractable text)."""
    return (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]"
        b"/Contents 4 0 R/Parent 2 0 R>>endobj\n"
        b"4 0 obj<</Length 44>>\nstream\nBT /F1 12 Tf 100 700 Td(Hello World)Tj ET\nendstream\nendobj\n"
        b"xref\n0 5\n0000000000 65535 f\n"
        b"trailer<</Size 5/Root 1 0 R>>\nstartxref\n9\n%%EOF"
    )
