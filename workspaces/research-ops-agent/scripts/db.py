"""Database management CLI for research-ops-agent.

Usage (run from workspace root):

  python scripts/db.py upgrade              # apply all pending migrations
  python scripts/db.py downgrade            # roll back one migration
  python scripts/db.py downgrade <rev>      # roll back to specific revision
  python scripts/db.py current              # show current applied revision
  python scripts/db.py history             # list all migration history
  python scripts/db.py new-migration <name> # generate autogenerate migration
  python scripts/db.py bootstrap           # dev/test only: create_all_tables()

Environment
-----------
DATABASE_URL in .env (or env var) controls which database is used.

Examples:

  # Apply migrations to the default DB from .env
  python scripts/db.py upgrade

  # Apply migrations to a specific Postgres instance
  DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/db python scripts/db.py upgrade

  # See what would run (offline SQL dump, no connection needed)
  alembic upgrade head --sql
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

# Ensure workspace root is on sys.path so apps.api imports work.
_WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_WORKSPACE_ROOT))


def _alembic(*args: str) -> int:
    """Run alembic with *args from the workspace root. Returns exit code."""
    cmd = [sys.executable, "-m", "alembic", *args]
    result = subprocess.run(cmd, cwd=str(_WORKSPACE_ROOT))
    return result.returncode


def cmd_upgrade(rev: str = "head") -> None:
    """Apply all pending migrations (or up to *rev*)."""
    print(f"[db] Running: alembic upgrade {rev}")
    sys.exit(_alembic("upgrade", rev))


def cmd_downgrade(rev: str = "-1") -> None:
    """Roll back one migration (or to *rev*)."""
    print(f"[db] Running: alembic downgrade {rev}")
    sys.exit(_alembic("downgrade", rev))


def cmd_current() -> None:
    """Show current migration revision."""
    sys.exit(_alembic("current"))


def cmd_history() -> None:
    """List full migration history."""
    sys.exit(_alembic("history", "--verbose"))


def cmd_new_migration(name: str) -> None:
    """Autogenerate a new migration comparing models to DB state.

    Requires a live database connection that matches the DATABASE_URL.
    """
    print(f"[db] Generating migration: {name!r}")
    sys.exit(_alembic("revision", "--autogenerate", "-m", name))


def cmd_bootstrap() -> None:
    """DEV / TEST ONLY: create all tables via SQLAlchemy create_all().

    This bypasses Alembic entirely.  Use ONLY for:
      - local development with SQLite (the default)
      - integration tests (conftest.py calls this internally)

    DO NOT use this against a Postgres production database.
    Always use `alembic upgrade head` for any managed environment.
    """
    import asyncio
    from apps.api.config import get_settings
    from apps.api.database import create_all_tables, init_engine

    settings = get_settings()
    print(f"[db] bootstrap: create_all_tables() → {settings.database_url}")
    print("[db] WARNING: this is NOT the production migration path.")

    init_engine(settings.database_url)
    asyncio.run(create_all_tables())
    print("[db] Done.")


# ── Entry point ───────────────────────────────────────────────────────────────

_COMMANDS = {
    "upgrade": cmd_upgrade,
    "downgrade": cmd_downgrade,
    "current": cmd_current,
    "history": cmd_history,
    "new-migration": cmd_new_migration,
    "bootstrap": cmd_bootstrap,
}

_USAGE = """Usage: python scripts/db.py <command> [args]

Commands:
  upgrade [rev]           Apply pending migrations (default: head)
  downgrade [rev]         Roll back (default: -1)
  current                 Show current revision
  history                 Show migration history
  new-migration <name>    Generate autogenerate migration (needs live DB)
  bootstrap               DEV ONLY — create_all_tables() without Alembic
"""

if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        print(_USAGE)
        sys.exit(1)

    command = args[0]
    rest = args[1:]

    if command not in _COMMANDS:
        print(f"Unknown command: {command!r}\n{_USAGE}")
        sys.exit(1)

    fn = _COMMANDS[command]
    if rest:
        fn(*rest)
    else:
        fn()
