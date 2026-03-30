"""Initial schema — all tables present before Alembic was introduced.

This migration captures the complete schema as of Phase 4 (Session 5).
It is safe to run on both fresh and existing databases:
  - Fresh database   → creates all tables from scratch.
  - Existing database → run `alembic stamp 0001_initial_schema` to mark this
    migration as done without executing DDL.

Revision ID: 0001_initial_schema
Revises: —
Create Date: 2026-03-30
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── users ─────────────────────────────────────────────
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.Text, nullable=False),
        sa.Column("display_name", sa.Text, nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("api_key_hash", sa.Text, nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("email"),
    )

    # ── tickets ───────────────────────────────────────────
    op.create_table(
        "tickets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("idempotency_key", sa.String(128), nullable=True, unique=True),
        sa.Column("subject", sa.Text, nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("customer_email", sa.Text, nullable=False),
        sa.Column("source_channel", sa.String(32), nullable=False, server_default="api"),
        sa.Column("status", sa.String(32), nullable=False, server_default="OPEN"),
        sa.Column("category", sa.String(64), nullable=True),
        sa.Column("sub_category", sa.String(64), nullable=True),
        sa.Column("confidence", sa.Float, nullable=True),
        sa.Column("priority", sa.String(16), nullable=True),
        sa.Column("assignee_id", sa.String(36), nullable=True),
        sa.Column("current_run_id", sa.String(36), nullable=True),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("escalation_reason", sa.Text, nullable=True),
        sa.Column("escalated_to", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_tickets_status", "tickets", ["status"])
    op.create_index("ix_tickets_category", "tickets", ["category"])
    op.create_index("ix_tickets_created_at", "tickets", ["created_at"])

    # ── agent_runs ────────────────────────────────────────
    op.create_table(
        "agent_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ticket_id", sa.String(36), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="QUEUED"),
        sa.Column("total_prompt_tokens", sa.Integer, nullable=False, server_default="0"),
        sa.Column("total_completion_tokens", sa.Integer, nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_agent_runs_ticket_id", "agent_runs", ["ticket_id"])
    op.create_index("ix_agent_runs_status", "agent_runs", ["status"])

    # ── agent_steps ───────────────────────────────────────
    op.create_table(
        "agent_steps",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("ticket_id", sa.String(36), nullable=False),
        sa.Column("node_name", sa.String(64), nullable=False),
        sa.Column("sequence_order", sa.Integer, nullable=False),
        sa.Column("input_summary", sa.Text, nullable=True),
        sa.Column("output_summary", sa.Text, nullable=True),
        sa.Column("full_prompt", sa.Text, nullable=True),
        sa.Column("llm_model", sa.String(64), nullable=True),
        sa.Column("prompt_tokens", sa.Integer, nullable=True),
        sa.Column("completion_tokens", sa.Integer, nullable=True),
        sa.Column("duration_ms", sa.Integer, nullable=True),
        sa.Column("error", sa.Text, nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_steps_run_id", "agent_steps", ["run_id"])
    op.create_index("ix_agent_steps_ticket_id", "agent_steps", ["ticket_id"])

    # ── audit_events ──────────────────────────────────────
    op.create_table(
        "audit_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ticket_id", sa.String(36), nullable=True),
        sa.Column("actor", sa.String(64), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("detail", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_events_ticket_id", "audit_events", ["ticket_id"])
    op.create_index("ix_audit_events_action", "audit_events", ["action"])
    op.create_index("ix_audit_events_created_at", "audit_events", ["created_at"])

    # ── ticket_drafts ─────────────────────────────────────
    op.create_table(
        "ticket_drafts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ticket_id", sa.String(36), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("citations", sa.Text, nullable=True),
        sa.Column("char_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("draft_type", sa.String(16), nullable=False, server_default="stub"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ticket_drafts_ticket_id", "ticket_drafts", ["ticket_id"])
    op.create_index("ix_ticket_drafts_run_id", "ticket_drafts", ["run_id"])

    # ── ticket_reviews ────────────────────────────────────
    op.create_table(
        "ticket_reviews",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ticket_id", sa.String(36), nullable=False),
        sa.Column("draft_id", sa.String(36), nullable=False),
        sa.Column("reviewer_actor", sa.String(64), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("final_reply", sa.Text, nullable=True),
        sa.Column("reject_reason", sa.Text, nullable=True),
        sa.Column("escalate_to", sa.String(128), nullable=True),
        sa.Column("escalate_reason", sa.Text, nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ticket_reviews_ticket_id", "ticket_reviews", ["ticket_id"])

    # ── ticket_messages ───────────────────────────────────
    op.create_table(
        "ticket_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ticket_id", sa.String(36), nullable=False),
        sa.Column("direction", sa.String(16), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("sender", sa.Text, nullable=False),
        sa.Column("source", sa.String(32), nullable=False, server_default="api"),
        sa.Column("draft_id", sa.String(36), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ticket_messages_ticket_id", "ticket_messages", ["ticket_id"])
    op.create_index("ix_ticket_messages_sent_at", "ticket_messages", ["sent_at"])

    # ── knowledge_sources ─────────────────────────────────
    op.create_table(
        "knowledge_sources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("domain", sa.String(50), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_sources_domain", "knowledge_sources", ["domain"])

    # ── knowledge_documents ───────────────────────────────
    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "source_id",
            sa.String(36),
            sa.ForeignKey("knowledge_sources.id"),
            nullable=False,
        ),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("chunk_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_knowledge_documents_source_id", "knowledge_documents", ["source_id"])
    op.create_index("ix_knowledge_documents_content_hash", "knowledge_documents", ["content_hash"])
    op.create_index("ix_knowledge_documents_status", "knowledge_documents", ["status"])

    # ── eval_results ──────────────────────────────────────
    op.create_table(
        "eval_results",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(36), nullable=True),
        sa.Column("ticket_id", sa.String(36), nullable=True),
        sa.Column("predicted_category", sa.String(64), nullable=True),
        sa.Column("predicted_sub_category", sa.String(64), nullable=True),
        sa.Column("classify_confidence", sa.Float, nullable=True),
        sa.Column("retrieval_quality", sa.String(20), nullable=True),
        sa.Column("first_hit_quality", sa.String(20), nullable=True),
        sa.Column("final_hit_quality", sa.String(20), nullable=True),
        sa.Column("chunks_retrieved", sa.Integer, nullable=True),
        sa.Column("max_similarity", sa.Float, nullable=True),
        sa.Column("domain_mismatches", sa.Integer, nullable=True),
        sa.Column("queries_tried", sa.Text, nullable=True),
        sa.Column("chunk_sources", sa.Text, nullable=True),
        sa.Column("rewrite_attempted", sa.Boolean, nullable=True),
        sa.Column("rewrite_count", sa.Integer, nullable=True),
        sa.Column("draft_type", sa.String(20), nullable=True),
        sa.Column("draft_char_count", sa.Integer, nullable=True),
        sa.Column("citation_count", sa.Integer, nullable=True),
        sa.Column("risk_flags", sa.Text, nullable=True),
        sa.Column("policy_flags", sa.Text, nullable=True),
        sa.Column("hitl_triggered", sa.Boolean, nullable=True),
        sa.Column("hitl_reason", sa.String(64), nullable=True),
        sa.Column("operator_action", sa.String(16), nullable=True),
        sa.Column("operator_edited", sa.Boolean, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_eval_results_run_id", "eval_results", ["run_id"])
    op.create_index("ix_eval_results_ticket_id", "eval_results", ["ticket_id"])
    op.create_index("ix_eval_results_created_at", "eval_results", ["created_at"])


def downgrade() -> None:
    # Drop in reverse dependency order
    op.drop_table("eval_results")
    op.drop_table("knowledge_documents")
    op.drop_table("knowledge_sources")
    op.drop_table("ticket_messages")
    op.drop_table("ticket_reviews")
    op.drop_table("ticket_drafts")
    op.drop_table("audit_events")
    op.drop_table("agent_steps")
    op.drop_table("agent_runs")
    op.drop_table("tickets")
    op.drop_table("users")
