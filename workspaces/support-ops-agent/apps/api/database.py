"""
Database engine, session factory, and initialisation.

Supports both SQLite (dev/test via aiosqlite) and PostgreSQL (production via
asyncpg).  The URL is taken from settings.database_url / DATABASE_URL env var.

Production path
---------------
  - Set CREATE_DB_ON_STARTUP=false and run `alembic upgrade head` explicitly
    (handled by the Docker entrypoint).

Dev / test path
---------------
  - Leave CREATE_DB_ON_STARTUP=true (default).  init_db() calls create_all
    which creates all tables defined in models/.  No Alembic run needed.
  - For an existing SQLite dev database, run `alembic stamp head` once to mark
    all migrations as applied before switching to Alembic-managed upgrades.
"""
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from config import get_settings

# ── Engine ────────────────────────────────────────────────
_engine = None
_session_factory = None


def _get_engine():
    global _engine
    if _engine is None:
        settings = get_settings()
        connect_args = {}
        url = settings.database_url
        if url.startswith("sqlite"):
            connect_args["check_same_thread"] = False
        pool_kwargs: dict = {}
        if url.startswith("postgresql"):
            # Postgres: connection pool tuning
            pool_kwargs = {"pool_size": 5, "max_overflow": 10, "pool_pre_ping": True}
        _engine = create_async_engine(
            url,
            echo=settings.debug,
            connect_args=connect_args,
            **pool_kwargs,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=_get_engine(),
            expire_on_commit=False,
            class_=AsyncSession,
        )
    return _session_factory


# ── Base ──────────────────────────────────────────────────
class Base(DeclarativeBase):
    """All ORM models extend this base."""
    pass


async def init_db() -> None:
    """Create all tables (dev/test mode only).

    Called from main.py lifespan ONLY when settings.create_db_on_startup is
    True.  In production, tables are managed by Alembic migrations; set
    CREATE_DB_ON_STARTUP=false so this function is not called.
    """
    import models  # noqa: F401 — import all models to register them with Base.metadata

    engine = _get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
