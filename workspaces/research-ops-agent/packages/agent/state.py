"""ResearchState — the shared state contract for the LangGraph research workflow.

Each field is owned by a specific node (or the worker bootstrapper).
Keeping the contract in one file makes it easy to audit data flow.

Field ownership
---------------
worker (before graph)    → task_id, run_id, brief
ingest_brief             → brief (normalised)
plan_research            → plan
route_tools              → tool_plan
gather_web_evidence      → web_evidence, tool_errors (appended)
gather_file_evidence     → file_evidence, tool_errors (appended)
merge_evidence           → evidence_candidates
synthesize_findings      → findings
draft_report             → report_markdown
apply_human_review       → needs_review, review_reasons
all nodes                → step_logs (each node appends one entry)
all skipped nodes        → reused_checkpoints (each skipped node appends its name)
"""
from __future__ import annotations

from typing import TypedDict


class ResearchState(TypedDict):
    # ── Identifiers ──────────────────────────────────────────────────────
    task_id: str
    run_id: str

    # ── Input ────────────────────────────────────────────────────────────
    brief: str

    # ── Planning ─────────────────────────────────────────────────────────
    plan: list[str]
    # Each entry: {"tool": "web_search"|"file_search", "query": "..."}
    tool_plan: list[dict]

    # ── Evidence gathering (per-tool channel) ────────────────────────────
    # Keep separate so gather nodes don't overwrite each other's output.
    web_evidence: list[dict]     # from gather_web_evidence
    file_evidence: list[dict]    # from gather_file_evidence
    # Merged + deduplicated + sorted by score in merge_evidence
    evidence_candidates: list[dict]

    # ── Tool failure log (append-only, shared across gather nodes) ───────
    # Each entry: {"connector": str, "error": str, "query": str}
    tool_errors: list[dict]

    # ── Synthesis ────────────────────────────────────────────────────────
    findings: str            # intermediate synthesis text
    report_markdown: str     # final markdown report with [N] citations

    # ── Human-in-the-loop ────────────────────────────────────────────────
    needs_review: bool
    review_reasons: list[str]

    # ── Execution trace ──────────────────────────────────────────────────
    # Append-only; worker uses this to write AgentStep records in DB.
    # Each entry: {"step": str, "status": "ok"|"error"|"review_required"|"skipped", "detail": str}
    step_logs: list[dict]
    # ── LLM governance (append-only) ─────────────────────────────────────────
    # Each entry produced by make_llm_record(); worker persists to llm_calls table.
    llm_calls: list[dict]    # Version tag applied to every LlmCall record for this run.
    # Set once by the worker from run.prompt_version (= settings.default_prompt_version).
    # Nodes must NOT hardcode this value; they read it from state.
    prompt_version: str
    # Model identifier — set once by the worker from run.model_name
    # (= settings.default_model_name).  _model_name() reads this from state
    # so the entire run uses the same model that was recorded on the run record.
    model_name: str
    # ── Partial resume ────────────────────────────────────────────────────────
    # When set, nodes before this checkpoint skip their computation.
    # Valid values: None | "plan_research" | "route_tools" | "draft_report"
    #               | "synthesize_findings"
    resume_from: str | None

    # Optional operator instruction written at review time.
    operator_note: str | None

    # Names of nodes that were skipped due to resume_from (append-only).
    # Populated at runtime — each skipped node appends its own name.
    # Persisted to reused_checkpoints_json on the ResearchRun record.
    reused_checkpoints: list[str]
