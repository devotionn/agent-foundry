"""LangGraph node implementations for the Phase 3 research workflow.

Nine nodes, each an async function:  state -> partial_state_update.

Mock / Real boundary
--------------------
All LLM-backed nodes dispatch through ``packages.shared.llm.llm_call()``:
  - ``model_name == "mock"``  -> deterministic mock result (default; for tests)
  - any other model name      -> real OpenAI-compatible endpoint with fallback

All connector calls go through ``connector.search_safe()`` which enforces the
``connector_timeout_seconds`` / ``connector_max_retries`` settings and raises
a typed ``ConnectorError(kind=...)`` on failure.

Error classification stored in ``tool_errors``:
  timeout | transport_error | schema_error | empty_result

  ingest_brief         -- validate + normalise
  plan_research        -- decompose brief into questions  [LLM -> PlanOutput]
  route_tools          -- plan tool calls per question    [LLM -> ToolPlanOutput]
  gather_web_evidence  -- web search                      [connector.search_safe]
  gather_file_evidence -- file / RAG search               [connector.search_safe]
  merge_evidence       -- deduplicate + sort              [deterministic]
  synthesize_findings  -- extract key insights            [LLM -> FindingsOutput]
  draft_report         -- build markdown with citations   [LLM -> ReportOutput]
  apply_human_review   -- run HITL heuristics             [rules]
"""
from __future__ import annotations

from packages.agent.heuristics import check_needs_review
from packages.agent.state import ResearchState
from packages.connectors.base import ConnectorError
from packages.connectors.file_search import FileSearchConnector
from packages.connectors.web_search import WebSearchConnector
from packages.shared.llm import (
    FindingsOutput,
    PlanOutput,
    ReportOutput,
    ToolPlanOutput,
    llm_call,
    _mock_plan,
    _mock_tool_plan,
    _mock_findings,
    _mock_report,
)

# -- Helpers ------------------------------------------------------------------


def _append_log(state: ResearchState, step: str, status: str, detail: str) -> list[dict]:
    return list(state.get("step_logs", [])) + [{"step": step, "status": status, "detail": detail}]


def _append_llm_call(state: ResearchState, record: dict) -> list[dict]:
    return list(state.get("llm_calls", [])) + [record]


def _model_name(state: ResearchState) -> str:
    """Return the model name from state, falling back to settings then 'mock'."""
    m = state.get("model_name")
    if m:
        return m
    try:
        from apps.api.config import get_settings
        name = get_settings().default_model_name
        return name if name else "mock"
    except Exception:
        return "mock"


def _prompt_version(state: ResearchState) -> str:
    """Return the prompt version from state, falling back to settings then 'v0'."""
    v = state.get("prompt_version")
    if v:
        return v
    try:
        from apps.api.config import get_settings
        return get_settings().default_prompt_version
    except Exception:
        return "v0"


# Maps each valid resume_from checkpoint to the exact set of node names that
# should be skipped entirely when that checkpoint is active.
#
# Checkpoint semantics (what the operator wants to re-execute):
#
#  plan_research       skip: ingest_brief
#                      re-run: plan_research �� ... �� apply_human_review
#
#  route_tools         skip: ingest_brief, plan_research   (reuses plan)
#                      re-run: route_tools �� ... �� apply_human_review
#
#  draft_report        skip: ingest_brief �� ... �� merge_evidence  (reuses evidence)
#                      re-run: synthesize_findings, draft_report, apply_human_review
#
#  synthesize_findings skip: ingest_brief �� ... �� synthesize_findings  (reuses findings)
#                      re-run: draft_report, apply_human_review
_RESUME_SKIP_SETS: dict[str, frozenset[str]] = {
    "plan_research": frozenset({
        "ingest_brief",
    }),
    "route_tools": frozenset({
        "ingest_brief",
        "plan_research",
    }),
    "draft_report": frozenset({
        "ingest_brief",
        "plan_research",
        "route_tools",
        "gather_web_evidence",
        "gather_file_evidence",
        "merge_evidence",
    }),
    "synthesize_findings": frozenset({
        "ingest_brief",
        "plan_research",
        "route_tools",
        "gather_web_evidence",
        "gather_file_evidence",
        "merge_evidence",
        "synthesize_findings",
    }),
}


def _should_skip(state: ResearchState, node_name: str) -> bool:
    resume_from = state.get("resume_from")
    if not resume_from:
        return False
    return node_name in _RESUME_SKIP_SETS.get(resume_from, frozenset())


def _append_reused(state: ResearchState, node_name: str) -> list[str]:
    """Return an updated reused_checkpoints list with *node_name* appended.

    Called only from the skip branch of each node so the list accumulates
    exactly the nodes that were genuinely bypassed for this run.
    """
    return list(state.get("reused_checkpoints", [])) + [node_name]


# -- Node 1: ingest_brief -----------------------------------------------------


async def ingest_brief(state: ResearchState) -> dict:
    """Validate and normalise the research brief."""
    if _should_skip(state, "ingest_brief"):
        return {
            "reused_checkpoints": _append_reused(state, "ingest_brief"),
            "step_logs": _append_log(state, "ingest_brief", "skipped",
                                     "Skipped -- resuming from later checkpoint"),
        }
    brief = state["brief"].strip()
    if not brief:
        raise ValueError("Brief must not be empty")
    return {
        "brief": brief,
        "step_logs": _append_log(state, "ingest_brief", "ok",
                                  f"Brief accepted ({len(brief)} chars)"),
    }


# -- Node 2: plan_research ----------------------------------------------------


async def plan_research(state: ResearchState) -> dict:
    """Decompose the brief into a structured research plan (LLM -> PlanOutput)."""
    if _should_skip(state, "plan_research"):
        return {
            "reused_checkpoints": _append_reused(state, "plan_research"),
            "step_logs": _append_log(state, "plan_research", "skipped",
                                     "Skipped -- resuming from later checkpoint"),
        }
    model = _model_name(state)
    brief = state["brief"]
    prompt = (
        f"Decompose this research brief into 3-5 focused research questions.\n"
        f"Return JSON: {{\"questions\": [\"Q1\", \"Q2\", ...]}}\n\n"
        f"Brief: {brief}"
    )
    output, record = await llm_call(
        node_name="plan_research",
        prompt=prompt,
        output_schema=PlanOutput,
        mock_fn=_mock_plan,
        mock_args=(brief,),
        model_name=model,
        prompt_version=_prompt_version(state),
        temperature=0.0,
        max_tokens=512,
        prompt_tokens_hint=len(brief.split()),
    )
    error_tag = f" [error={record['error_type']}]" if record.get("error_type") else ""
    return {
        "plan": output.questions,
        "llm_calls": _append_llm_call(state, record),
        "step_logs": _append_log(state, "plan_research", "ok",
                                  f"Generated {len(output.questions)} research questions{error_tag}"),
    }


# -- Node 3: route_tools ------------------------------------------------------


async def route_tools(state: ResearchState) -> dict:
    """Plan tool calls for each research question (LLM -> ToolPlanOutput)."""
    if _should_skip(state, "route_tools"):
        return {
            "reused_checkpoints": _append_reused(state, "route_tools"),
            "step_logs": _append_log(state, "route_tools", "skipped",
                                     "Skipped -- resuming from later checkpoint"),
        }
    model = _model_name(state)
    plan = state.get("plan", [])
    plan_text = "\n".join(f"- {q}" for q in plan)
    prompt = (
        f"For each research question, assign one or more tools "
        f"(web_search, file_search).\n"
        f"Return JSON: {{\"assignments\": [{{\"tool\": \"web_search\", \"query\": \"...\"}}]}}\n\n"
        f"Questions:\n{plan_text}"
    )
    output, record = await llm_call(
        node_name="route_tools",
        prompt=prompt,
        output_schema=ToolPlanOutput,
        mock_fn=_mock_tool_plan,
        mock_args=(plan,),
        model_name=model,
        prompt_version=_prompt_version(state),
        temperature=0.0,
        max_tokens=256,
        prompt_tokens_hint=sum(len(q.split()) for q in plan),
    )
    tool_plan = [{"tool": e.tool, "query": e.query} for e in output.assignments]
    web_count = sum(1 for t in tool_plan if t["tool"] == "web_search")
    file_count = sum(1 for t in tool_plan if t["tool"] == "file_search")
    error_tag = f" [error={record['error_type']}]" if record.get("error_type") else ""
    return {
        "tool_plan": tool_plan,
        "llm_calls": _append_llm_call(state, record),
        "step_logs": _append_log(state, "route_tools", "ok",
                                  f"Planned {len(tool_plan)} calls "
                                  f"(web:{web_count} file:{file_count}){error_tag}"),
    }


# -- Node 4: gather_web_evidence ----------------------------------------------


async def gather_web_evidence(state: ResearchState) -> dict:
    """Run web_search queries using the timeout+retry lifecycle.

    Uses ``connector.search_safe()`` which enforces ``connector_timeout_seconds``
    and ``connector_max_retries`` from settings.
    """
    if _should_skip(state, "gather_web_evidence"):
        return {
            "reused_checkpoints": _append_reused(state, "gather_web_evidence"),
            "step_logs": _append_log(state, "gather_web_evidence", "skipped",
                                     "Skipped -- evidence pre-populated from parent run"),
        }
    connector = WebSearchConnector()
    tool_errors = list(state.get("tool_errors", []))
    web_evidence: list[dict] = []

    web_queries = [t for t in state.get("tool_plan", []) if t["tool"] == "web_search"]
    total_retries = 0
    for item in web_queries:
        try:
            candidates, meta = await connector.search_safe(item["query"], max_results=3)
            web_evidence.extend(c.to_dict() for c in candidates)
            total_retries += meta.retry_count
        except ConnectorError as exc:
            tool_errors.append({
                "connector": exc.connector_name,
                "error": str(exc),
                "query": exc.query,
                "kind": exc.kind.value,
                "retry_count": exc.retry_count,
            })

    retry_note = f" retries={total_retries}" if total_retries else ""
    return {
        "web_evidence": web_evidence,
        "tool_errors": tool_errors,
        "step_logs": _append_log(state, "gather_web_evidence", "ok",
                                  f"{len(web_evidence)} results from "
                                  f"{len(web_queries)} web queries{retry_note}"),
    }


# -- Node 5: gather_file_evidence ---------------------------------------------


async def gather_file_evidence(state: ResearchState) -> dict:
    """Run file_search queries using the timeout+retry lifecycle."""
    if _should_skip(state, "gather_file_evidence"):
        return {
            "reused_checkpoints": _append_reused(state, "gather_file_evidence"),
            "step_logs": _append_log(state, "gather_file_evidence", "skipped",
                                     "Skipped -- evidence pre-populated from parent run"),
        }
    connector = FileSearchConnector()
    tool_errors = list(state.get("tool_errors", []))
    file_evidence: list[dict] = []

    file_queries = [t for t in state.get("tool_plan", []) if t["tool"] == "file_search"]
    total_retries = 0
    for item in file_queries:
        try:
            candidates, meta = await connector.search_safe(item["query"], max_results=2)
            file_evidence.extend(c.to_dict() for c in candidates)
            total_retries += meta.retry_count
        except ConnectorError as exc:
            tool_errors.append({
                "connector": exc.connector_name,
                "error": str(exc),
                "query": exc.query,
                "kind": exc.kind.value,
                "retry_count": exc.retry_count,
            })

    retry_note = f" retries={total_retries}" if total_retries else ""
    return {
        "file_evidence": file_evidence,
        "tool_errors": tool_errors,
        "step_logs": _append_log(state, "gather_file_evidence", "ok",
                                  f"{len(file_evidence)} results from "
                                  f"{len(file_queries)} file queries{retry_note}"),
    }


# -- Node 6: merge_evidence ---------------------------------------------------


async def merge_evidence(state: ResearchState) -> dict:
    """Merge web + file evidence, deduplicate by source_uri, sort by score."""
    if _should_skip(state, "merge_evidence"):
        return {
            "reused_checkpoints": _append_reused(state, "merge_evidence"),
            "step_logs": _append_log(state, "merge_evidence", "skipped",
                                     f"Skipped -- using {len(state.get('evidence_candidates', []))} "
                                     "pre-populated evidence items from parent run"),
        }
    all_evidence = list(state.get("web_evidence", [])) + list(state.get("file_evidence", []))

    seen: set[str] = set()
    unique: list[dict] = []
    for e in all_evidence:
        uri = e.get("source_uri", "")
        if uri not in seen:
            seen.add(uri)
            unique.append(e)

    unique.sort(key=lambda x: x.get("score", 0), reverse=True)

    return {
        "evidence_candidates": unique,
        "step_logs": _append_log(state, "merge_evidence", "ok",
                                  f"{len(unique)} unique items "
                                  f"(from {len(all_evidence)} total)"),
    }


# -- Node 7: synthesize_findings ----------------------------------------------


async def synthesize_findings(state: ResearchState) -> dict:
    """Extract key insights from evidence (LLM -> FindingsOutput).

    Skipped only for resume_from="synthesize_findings" (pre-populated findings
    from the parent run are passed in directly so draft_report can proceed).

    For resume_from="draft_report", this node still runs -- it re-synthesises
    from the pre-populated evidence so draft_report gets fresh findings text.
    """
    if _should_skip(state, "synthesize_findings"):
        return {
            "reused_checkpoints": _append_reused(state, "synthesize_findings"),
            "step_logs": _append_log(state, "synthesize_findings", "skipped",
                                     "Skipped -- using parent run findings"),
        }
    model = _model_name(state)
    evidence = state.get("evidence_candidates", [])[:6]
    plan = state.get("plan", [])

    evidence_text = "\n".join(
        f"[{i}] {e.get('title','')}: {e.get('excerpt','')[:200]}"
        for i, e in enumerate(evidence, 1)
    )
    plan_text = "\n".join(f"- {q}" for q in plan)
    prompt = (
        f"Synthesize key findings from the evidence below.\n"
        f"Return JSON: {{\"findings\": \"<markdown bullet-point summary>\"}}\n\n"
        f"Research questions:\n{plan_text}\n\n"
        f"Evidence:\n{evidence_text}"
    )
    output, record = await llm_call(
        node_name="synthesize_findings",
        prompt=prompt,
        output_schema=FindingsOutput,
        mock_fn=_mock_findings,
        mock_args=(evidence, plan),
        model_name=model,
        prompt_version=_prompt_version(state),
        temperature=0.0,
        max_tokens=1024,
        prompt_tokens_hint=sum(len(e.get("excerpt", "").split()) for e in evidence),
    )
    error_tag = f" [error={record['error_type']}]" if record.get("error_type") else ""
    return {
        "findings": output.findings,
        "llm_calls": _append_llm_call(state, record),
        "step_logs": _append_log(state, "synthesize_findings", "ok",
                                  f"Synthesized {len(evidence)} evidence items{error_tag}"),
    }


# -- Node 8: draft_report -----------------------------------------------------


async def draft_report(state: ResearchState) -> dict:
    """Produce a markdown research report with inline [N] citations (LLM -> ReportOutput)."""
    model = _model_name(state)
    brief = state.get("brief", "")
    plan = state.get("plan", [])
    evidence = state.get("evidence_candidates", [])
    findings = state.get("findings", "")

    evidence_text = "\n".join(
        f"[{i}] {e.get('title','')}: {e.get('excerpt','')[:200]}"
        for i, e in enumerate(evidence[:8], 1)
    )
    refs = "\n".join(
        f"[{i}] {e.get('title','Untitled')} <{e.get('source_uri','')}>"
        for i, e in enumerate(evidence, 1)
    )
    prompt = (
        f"Write a research report in markdown. Include inline [N] citations.\n"
        f"Return JSON: {{\"report_markdown\": \"<full markdown report>\"}}\n\n"
        f"Brief: {brief[:200]}\n\n"
        f"Findings:\n{findings}\n\n"
        f"Evidence (use for [N] citations):\n{evidence_text}\n\n"
        f"References:\n{refs}"
    )
    output, record = await llm_call(
        node_name="draft_report",
        prompt=prompt,
        output_schema=ReportOutput,
        mock_fn=_mock_report,
        mock_args=(brief, findings, evidence),
        model_name=model,
        prompt_version=_prompt_version(state),
        temperature=0.0,
        max_tokens=4096,
        prompt_tokens_hint=len(findings.split()),
    )
    error_tag = f" [error={record['error_type']}]" if record.get("error_type") else ""
    return {
        "report_markdown": output.report_markdown,
        "llm_calls": _append_llm_call(state, record),
        "step_logs": _append_log(state, "draft_report", "ok",
                                  f"Draft: {len(evidence)} citations, "
                                  f"{len(output.report_markdown)} chars{error_tag}"),
    }


# -- Node 9: apply_human_review -----------------------------------------------


async def apply_human_review(state: ResearchState) -> dict:
    """Run HITL heuristics to decide if human review is required."""
    needs_review, reasons = check_needs_review(state)
    status = "review_required" if needs_review else "ok"
    detail = (f"NEEDS REVIEW: {'; '.join(reasons)}" if needs_review
              else "Quality checks passed -- run can auto-succeed")
    return {
        "needs_review": needs_review,
        "review_reasons": reasons,
        "step_logs": _append_log(state, "apply_human_review", status, detail),
    }
