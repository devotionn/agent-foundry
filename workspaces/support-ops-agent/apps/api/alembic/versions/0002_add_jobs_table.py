"""Add jobs table — durable task queue for AGENT_RUN and INGEST jobs.

Replaces FastAPI BackgroundTasks with a persistent job queue so that:
  - In-flight jobs survive API restarts (status=QUEUED / RUNNING retained).
  - Failed jobs are retried up to max_retries, then moved to DEAD.
  - A separate worker process polls and executes jobs with a heartbeat lease.

Revision ID: 0002_add_jobs_table
Revises: 0001_initial_schema
Create Date: 2026-03-30
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_add_jobs_table"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        # AGENT_RUN | INGEST
        sa.Column("job_type", sa.String(32), nullable=False),
        # JSON-encoded payload dict
        sa.Column("payload", sa.Text, nullable=False),
        # QUEUED | RUNNING | SUCCEEDED | FAILED | DEAD
        sa.Column("status", sa.String(16), nullable=False, server_default="QUEUED"),
        # Optional unique key for idempotency (re-enqueueing the same job is a no-op)
        sa.Column("idempotency_key", sa.String(256), nullable=True),
        # Retry tracking
        sa.Column("retry_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer, nullable=False, server_default="3"),
        sa.Column("last_error", sa.Text, nullable=True),
        # Lease: set when status=RUNNING; worker extends via heartbeat
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("idempotency_key", name="uq_jobs_idempotency_key"),
    )
    op.create_index("ix_jobs_job_type", "jobs", ["job_type"])
    op.create_index("ix_jobs_status", "jobs", ["status"])
    op.create_index("ix_jobs_created_at", "jobs", ["created_at"])
    op.create_index(
        "ix_jobs_idempotency_key", "jobs", ["idempotency_key"], unique=True
    )


def downgrade() -> None:
    op.drop_table("jobs")
