"""Alembic async migration environment for support-ops-agent.

Uses SQLAlchemy async engine so migrations run against both SQLite (dev) and
PostgreSQL (production) with the same code path.

How to run
----------
    cd apps/api
    python -m alembic upgrade head          # apply all pending migrations
    python -m alembic downgrade -1          # roll back one migration
    python -m alembic revision --autogenerate -m "describe change"

Brownfield note
---------------
If you are introducing Alembic to an existing database (created via
create_all), mark the initial migration as done without re-creating tables:

    python -m alembic stamp 0001_initial_schema
"""
from __future__ import annotations

import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

# Ensure apps/api is importable when env.py is loaded by alembic
HERE = Path(__file__).resolve().parent.parent  # apps/api
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

# Register all ORM models so target_metadata is complete
import models  # noqa: F401

from database import Base

# ── Alembic config ────────────────────────────────────────
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _database_url() -> str:
    """Resolve DB URL: alembic.ini override → Settings → error."""
    url = config.get_main_option("sqlalchemy.url")
    if url:
        return url
    from config import get_settings
    return get_settings().database_url


# ── Offline mode (generates SQL script, no live connection) ───────────────────

def run_migrations_offline() -> None:
    url = _database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


# ── Online mode (applies migrations against live DB) ──────────────────────────

def do_run_migrations(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    url = _database_url()
    engine = create_async_engine(url)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
