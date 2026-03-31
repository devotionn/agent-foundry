"""add_model_name_to_research_runs

``model_name`` records which LLM was used for the run at the time it was
created, providing a per-run governance anchor that complements the
per-call ``llm_calls.model_name``.  Added to the ORM in session 19 and
backfilled here as NOT NULL with the default ``'mock'`` so existing rows
remain valid.

Revision ID: 0002
Revises: 0001
Create Date: 2026-03-31
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "research_runs",
        sa.Column(
            "model_name",
            sa.String(128),
            nullable=False,
            server_default="mock",
        ),
    )


def downgrade() -> None:
    op.drop_column("research_runs", "model_name")
