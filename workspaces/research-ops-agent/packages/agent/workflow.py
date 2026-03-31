"""Research workflow — LangGraph StateGraph (Phase 3 — Evidence Ledger + HITL).

Graph topology (9 nodes, linear)
---------------------------------
  ingest_brief
       │
       ▼
  plan_research
       │
       ▼
  route_tools
       │
       ▼
  gather_web_evidence
       │
       ▼
  gather_file_evidence
       │
       ▼
  merge_evidence
       │
       ▼
  synthesize_findings
       │
       ▼
  draft_report
       │
       ▼
  apply_human_review
       │
       ▼
     END

After graph.ainvoke() / astream() completes:
  - final_state["evidence_candidates"] — list[dict] for EvidenceItem persistence
  - final_state["report_markdown"]     — markdown string for ReportDraft persistence
  - final_state["needs_review"]        — bool that sets NEEDS_REVIEW run status
  - final_state["step_logs"]           — list[dict] for AgentStep persistence

Usage (from the worker)
-----------------------
    from packages.agent.workflow import build_graph, initial_state

    graph = build_graph()
    state = initial_state(task_id="...", run_id="...", brief="...")

    # Stream — yields {node_name: state_delta} after each node completes
    async for chunk in graph.astream(state):
        node_name, delta = next(iter(chunk.items()))
        state.update(delta)   # merge delta into running state

    final_state = state   # contains all accumulated results
"""
from __future__ import annotations

from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph

from packages.agent.nodes import (
    apply_human_review,
    draft_report,
    gather_file_evidence,
    gather_web_evidence,
    ingest_brief,
    merge_evidence,
    plan_research,
    route_tools,
    synthesize_findings,
)
from packages.agent.state import ResearchState


def build_graph() -> CompiledStateGraph:
    """Compile and return the Phase 3 research workflow graph.

    The compiled graph is stateless and safe to reuse across invocations.
    """
    builder = StateGraph(ResearchState)

    # ── Add nodes ────────────────────────────────────────
    builder.add_node("ingest_brief", ingest_brief)
    builder.add_node("plan_research", plan_research)
    builder.add_node("route_tools", route_tools)
    builder.add_node("gather_web_evidence", gather_web_evidence)
    builder.add_node("gather_file_evidence", gather_file_evidence)
    builder.add_node("merge_evidence", merge_evidence)
    builder.add_node("synthesize_findings", synthesize_findings)
    builder.add_node("draft_report", draft_report)
    builder.add_node("apply_human_review", apply_human_review)

    # ── Wire edges (linear pipeline) ─────────────────────
    builder.set_entry_point("ingest_brief")
    builder.add_edge("ingest_brief", "plan_research")
    builder.add_edge("plan_research", "route_tools")
    builder.add_edge("route_tools", "gather_web_evidence")
    builder.add_edge("gather_web_evidence", "gather_file_evidence")
    builder.add_edge("gather_file_evidence", "merge_evidence")
    builder.add_edge("merge_evidence", "synthesize_findings")
    builder.add_edge("synthesize_findings", "draft_report")
    builder.add_edge("draft_report", "apply_human_review")
    builder.add_edge("apply_human_review", END)

    return builder.compile()


def initial_state(
    task_id: str,
    run_id: str,
    brief: str,
    resume_from: str | None = None,
    operator_note: str | None = None,
    plan: list[str] | None = None,
    tool_plan: list[dict] | None = None,
    evidence_candidates: list[dict] | None = None,
    findings: str | None = None,
    prompt_version: str | None = None,
    model_name: str | None = None,
) -> ResearchState:
    """Return initial state for a new (or resuming) run.

    When *resume_from* is set the caller may pre-populate *plan*,
    *tool_plan*, *evidence_candidates*, and *findings* from the previous
    run so that skipped nodes have meaningful data available to later nodes.

    *prompt_version* and *model_name* are the single sources of truth for
    the version tags that nodes write into their LlmCall governance records.
    The worker passes ``run.prompt_version`` and ``run.model_name`` here so
    the entire run — run metadata, every LlmCall row, and the eval fixture —
    all share the same version strings.
    When not supplied, values are read from ``settings``.

    Pre-population per checkpoint
    ------------------------------
    plan_research       : nothing (just skip ingest_brief)
    route_tools         : plan
    draft_report        : plan, tool_plan, evidence_candidates
    synthesize_findings : plan, tool_plan, evidence_candidates, findings
    """
    if prompt_version is None:
        try:
            from apps.api.config import get_settings
            prompt_version = get_settings().default_prompt_version
        except Exception:
            prompt_version = "v0"
    if model_name is None:
        try:
            from apps.api.config import get_settings
            model_name = get_settings().default_model_name or "mock"
        except Exception:
            model_name = "mock"
    return ResearchState(
        task_id=task_id,
        run_id=run_id,
        brief=brief,
        # Planning
        plan=plan or [],
        tool_plan=tool_plan or [],
        # Evidence channels
        web_evidence=[],
        file_evidence=[],
        evidence_candidates=evidence_candidates or [],
        tool_errors=[],
        # Synthesis
        findings=findings or "",
        report_markdown="",
        # HITL
        needs_review=False,
        review_reasons=[],
        # Trace
        step_logs=[],
        # Governance — version tags shared across all llm_calls in this run
        llm_calls=[],
        prompt_version=prompt_version,
        model_name=model_name,
        # Resume support
        resume_from=resume_from,
        operator_note=operator_note,
        # Populated at runtime by skipped nodes
        reused_checkpoints=[],
    )
