"""
Shared pytest fixtures for all test scopes.

Architecture
------------
- Each test gets its own isolated SQLite file via ``tmp_path``.
- ``NullPool`` ensures no connections leak across event-loop boundaries.
- The module-level ``_engine`` / ``_session_factory`` globals in
  ``apps.api.database`` are patched before TestClient starts so that
  the app's lifespan ``init_engine()`` call becomes a no-op (idempotent),
  and ``create_all_tables()`` targets the temporary test database.
- The ``get_db`` FastAPI dependency is overridden so every request uses
  the test session factory with an auto-committing ``session.begin()``.
- ``db_session()`` fixture exposes raw async DB access for worker/repo tests.

Environment isolation
---------------------
``_quarantine_env`` (session-scoped, autouse) removes any host env vars that
would corrupt ``Settings`` construction (e.g. ``DEBUG=release``, stray API
keys) and sets ``APP_ENV=test`` for the whole test session.

``_reset_settings_cache`` (function-scoped, autouse) clears the
``get_settings`` lru_cache before and after every test so that one test's
env-var patches cannot leak into the next.
"""
from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator, Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import apps.api.database as _db_mod
from apps.api.database import create_all_tables
from apps.api.deps import get_db
from apps.api.main import app

# Env vars that can cause Settings to reject or misconfigure at construction
# time.  We pull them out before the first Settings() is ever called.
_DANGEROUS_ENV_VARS = [
    "DEBUG",
    "STORE_FULL_PROMPTS",
    "CREATE_DB_ON_STARTUP",
    "ADMIN_API_KEYS",
    "ANALYST_API_KEYS",
    "REVIEWER_API_KEYS",
    "DATABASE_URL",
    "API_KEY_HEADER",
]


@pytest.fixture(autouse=True, scope="session")
def _quarantine_env():
    """Remove host env vars that corrupt Settings for the full test session."""
    saved = {k: os.environ.pop(k) for k in _DANGEROUS_ENV_VARS if k in os.environ}
    os.environ.setdefault("APP_ENV", "test")
    yield
    os.environ.update(saved)
    os.environ.pop("APP_ENV", None)


@pytest.fixture(autouse=True)
def _reset_settings_cache():
    """Clear lru_cache on settings + auth key helpers before/after every test."""
    from apps.api.config import get_settings
    from apps.api.auth import _admin_keys, _analyst_keys, _reviewer_keys

    get_settings.cache_clear()
    _admin_keys.cache_clear()
    _analyst_keys.cache_clear()
    _reviewer_keys.cache_clear()
    yield
    get_settings.cache_clear()
    _admin_keys.cache_clear()
    _analyst_keys.cache_clear()
    _reviewer_keys.cache_clear()



def _make_engine_and_factory(db_url: str):
    engine = create_async_engine(
        db_url,
        poolclass=NullPool,
        connect_args={"check_same_thread": False},
    )
    factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    return engine, factory


@pytest.fixture()
def test_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    """
    Provide a ``TestClient`` backed by a fresh, file-based SQLite database.

    Using a file (not ``:memory:``) + ``NullPool`` avoids any conflict
    between the setup event-loop and TestClient's internal anyio loop.
    """
    db_url = f"sqlite+aiosqlite:///{tmp_path}/test.db"
    engine, session_factory = _make_engine_and_factory(db_url)

    original_engine = _db_mod._engine
    original_factory = _db_mod._session_factory
    _db_mod._engine = engine
    _db_mod._session_factory = session_factory

    async def _override_get_db():
        async with session_factory() as session:
            async with session.begin():
                yield session

    app.dependency_overrides[get_db] = _override_get_db

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.pop(get_db, None)
    _db_mod._engine = original_engine
    _db_mod._session_factory = original_factory


@pytest.fixture()
def db_session_factory(tmp_path: Path):
    """Return a (db_url, session_factory) pair pointing at a fresh test DB.

    The database schema is created synchronously before yielding.
    Use this fixture in worker / repository tests that need raw DB access.
    """
    db_url = f"sqlite+aiosqlite:///{tmp_path}/worker_test.db"
    engine, factory = _make_engine_and_factory(db_url)

    # Patch module globals so create_all_tables() uses our test engine
    original_engine = _db_mod._engine
    original_factory = _db_mod._session_factory
    _db_mod._engine = engine
    _db_mod._session_factory = factory

    # Create schema synchronously
    asyncio.run(create_all_tables())

    yield db_url, factory

    _db_mod._engine = original_engine
    _db_mod._session_factory = original_factory
    asyncio.run(engine.dispose())

