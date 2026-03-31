"""add_storage_was_enabled_to_llm_calls

``storage_was_enabled`` records whether ``STORE_FULL_PROMPTS=true`` was
active when the row was written.  This lets the governance UI distinguish
between "storage was off — text was never captured" (False) and "storage
was on but the LLM call errored — text is null despite capture being
enabled" (True + null text).  Added to the ORM in session 20.

Existing rows receive ``false`` (server_default) which is the safe
backward-compatible interpretation: pre-migration calls had prompt text
set to NULL by the store_full_prompts=false path.

Revision ID: 0003
Revises: 0002
Create Date: 2026-03-31
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "llm_calls",
        sa.Column(
            "storage_was_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    op.drop_column("llm_calls", "storage_was_enabled")
