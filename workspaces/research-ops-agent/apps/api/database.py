"""
Async SQLAlchemy setup.

Usage
-----
1. Call ``init_engine(url)`` once at startup (idempotent — skips if already set).
2. **Production / Postgres**: run ``alembic upgrade head`` (via scripts/db.py)
   *before* starting the API.  Never call ``create_all_tables()`` against a
   managed database.
3. **Local dev / tests**: ``create_all_tables()`` is fine — it is the default
   behaviour when ``CREATE_DB_ON_STARTUP=true`` (the development default).
4. Inject ``get_session_factory()`` wherever you need a session.

Migration toolchain
-------------------
  python scripts/db.py upgrade        # apply pending Alembic migrations
  python scripts/db.py new-migration  # generate from current model state
  alembic upgrade head                # same as above, using alembic CLI
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

# ── Base ──────────────────────────────────────────────────────────────────────

class Base(DeclarativeBase):
    pass


# ── Engine + session factory (module-level singletons) ───────────────────────

_engine = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def init_engine(database_url: str, echo: bool = False) -> None:
    """Initialise the async engine.  No-op if already initialised."""
    global _engine, _session_factory
    if _engine is not None:
        return
    connect_args = {}
    if "sqlite" in database_url:
        connect_args["check_same_thread"] = False
    _engine = create_async_engine(database_url, echo=echo, connect_args=connect_args)
    _session_factory = async_sessionmaker(
        _engine, class_=AsyncSession, expire_on_commit=False
    )


def get_engine():
    if _engine is None:
        raise RuntimeError("DB engine not initialised — call init_engine() first.")
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    if _session_factory is None:
        raise RuntimeError("Session factory not initialised — call init_engine() first.")
    return _session_factory


async def create_all_tables() -> None:
    """Create all tables registered on Base.metadata (idempotent via checkfirst).

    ** DEV / TEST USE ONLY **
    This is the fast path for local SQLite development and pytest fixtures.
    It bypasses Alembic's version tracking entirely.

    For any managed environment (staging, production, Postgres) always run
    ``alembic upgrade head`` instead so the migration history stays consistent.
    """
    # Import models so they register their metadata before create_all runs
    import apps.api.models  # noqa: F401
    async with _engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.create_all(c, checkfirst=True))
