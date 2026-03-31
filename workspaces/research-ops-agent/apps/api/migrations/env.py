"""Alembic migration environment — async SQLAlchemy setup.

This env.py supports both the offline (SQL generation) and online
(live database) modes.  DATABASE_URL is read from the application
Settings so there is exactly one source of truth.

Running migrations
------------------
From the workspace root:

  # Apply all pending migrations
  alembic upgrade head

  # Roll back one step
  alembic downgrade -1

  # Generate a new migration from current model state
  alembic revision --autogenerate -m "add_column_x"

  # Override DATABASE_URL for a one-off command
  DATABASE_URL=postgresql+asyncpg://... alembic upgrade head

Notes
-----
- For tests, pytest uses ``create_all_tables()`` directly (fast, no Alembic).
  Tests should NOT run through this env.py.
- For production Postgres, always run ``alembic upgrade head`` as a
  pre-startup step (e.g. the ``migrate`` service in docker-compose.yml).
"""
from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

# Import Base and all ORM models so SQLAlchemy metadata is fully populated
# before autogenerate inspection runs.
from apps.api.database import Base
import apps.api.models  # noqa: F401 — side-effect: registers all table metadata

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _get_url() -> str:
    """Return DATABASE_URL from env var (highest priority) or app Settings."""
    env_url = os.environ.get("DATABASE_URL")
    if env_url:
        return env_url
    from apps.api.config import get_settings
    return get_settings().database_url


# ── Offline mode ──────────────────────────────────────────────────────────────
# Emits SQL to stdout without connecting to a live DB.
# Usage:  alembic upgrade head --sql


def run_migrations_offline() -> None:
    url = _get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


# ── Online mode ───────────────────────────────────────────────────────────────
# Connects to the live DB and runs migrations in a transaction.


def _do_run_migrations(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def _run_async_migrations() -> None:
    url = _get_url()
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(_do_run_migrations)
    await engine.dispose()


def run_migrations_online() -> None:
    asyncio.run(_run_async_migrations())


# ── Entry point ───────────────────────────────────────────────────────────────

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
