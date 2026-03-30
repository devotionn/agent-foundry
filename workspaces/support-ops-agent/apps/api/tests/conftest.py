"""
Shared pytest fixtures for all test layers.
"""
import hashlib
import os
import sys
import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


def _sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


async def _create_user(db_session, role: str) -> str:
    """Create a user with the given role and return their raw API key."""
    from models.user import User

    raw_key = f"test-{role}-key-{uuid.uuid4().hex[:8]}"
    user = User(
        id=str(uuid.uuid4()),
        email=f"test_{uuid.uuid4().hex[:6]}_{role}@test.com",
        display_name=f"Test {role.title()}",
        role=role,
        api_key_hash=_sha256(raw_key),
    )
    db_session.add(user)
    await db_session.flush()
    return raw_key

# ── Make packages importable ──────────────────────────────
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGES = os.path.join(os.path.dirname(ROOT), "..", "packages")
WORKER_DIR = os.path.join(os.path.dirname(ROOT), "worker")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.normpath(PACKAGES))
sys.path.insert(0, os.path.normpath(WORKER_DIR))

# ── Force test env vars before app imports ────────────────
os.environ.setdefault("DASHSCOPE_API_KEY", "test-key-not-used")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("EVAL_MOCK_LLM", "true")


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest_asyncio.fixture(scope="function")
async def db_session():
    """In-memory SQLite session for each test function."""
    # Import models to register them with Base.metadata
    import models  # noqa: F401

    from database import Base

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        yield session

    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def client(db_session):
    """Async HTTP test client wired to an in-memory DB."""
    from database import get_session_factory
    from main import app

    # Override the DB dependency
    async def override_db():
        yield db_session

    from deps import get_db
    app.dependency_overrides[get_db] = override_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest_asyncio.fixture(scope="function")
async def operator_headers(db_session):
    """X-API-Key headers for an operator-role test user."""
    raw_key = await _create_user(db_session, "operator")
    return {"X-API-Key": raw_key}


@pytest_asyncio.fixture(scope="function")
async def reviewer_headers(db_session):
    """X-API-Key headers for a reviewer-role test user."""
    raw_key = await _create_user(db_session, "reviewer")
    return {"X-API-Key": raw_key}


@pytest_asyncio.fixture(scope="function")
async def manager_headers(db_session):
    """X-API-Key headers for a manager-role test user."""
    raw_key = await _create_user(db_session, "manager")
    return {"X-API-Key": raw_key}


@pytest_asyncio.fixture(scope="function")
async def admin_headers(db_session):
    """X-API-Key headers for an admin-role test user."""
    raw_key = await _create_user(db_session, "admin")
    return {"X-API-Key": raw_key}
