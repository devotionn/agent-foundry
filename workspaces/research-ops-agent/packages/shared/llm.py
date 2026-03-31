"""Shared LLM caller — thin dispatch layer for mock/real model invocations.

Design
------
All four LLM-backed nodes (plan_research, route_tools, synthesize_findings,
draft_report) call ``llm_call()`` via this module.  The function:

  1. Checks ``settings.default_model_name``
  2. Dispatches to a mock implementation when model == "mock" (default)
  3. Dispatches to a real OpenAI-compatible endpoint otherwise

The mock path is always used in tests (no environment variables required).
The real path requires ``DASHSCOPE_API_KEY`` (or ``OPENAI_API_KEY``) + a
non-mock ``LLM_MODEL`` in settings.

Structured output
-----------------
Each call takes an ``output_schema`` (a Pydantic model class) and returns a
validated instance of that type.  On validation failure the function records
a ``schema_error`` in the governance record and falls back to the mock result.

Governance
----------
Every call returns both the parsed output AND an ``LlmCallRecord`` dict
(compatible with ``make_llm_record()``) so callers can append it to
``state["llm_calls"]`` without any extra plumbing.
"""
from __future__ import annotations

import json
import time
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from packages.shared.telemetry import make_llm_record

T = TypeVar("T", bound=BaseModel)


# ── Structured output schemas ─────────────────────────────────────────────────

class PlanOutput(BaseModel):
    """Output schema for plan_research."""
    questions: list[str]


class ToolPlanEntry(BaseModel):
    tool: str    # "web_search" | "file_search"
    query: str


class ToolPlanOutput(BaseModel):
    """Output schema for route_tools."""
    assignments: list[ToolPlanEntry]


class FindingsOutput(BaseModel):
    """Output schema for synthesize_findings."""
    findings: str


class ReportOutput(BaseModel):
    """Output schema for draft_report."""
    report_markdown: str


# ── Mock implementations ──────────────────────────────────────────────────────

def _mock_plan(brief: str) -> PlanOutput:
    """Deterministic keyword-extraction plan (same logic as pre-upgrade)."""
    import re
    stops = {"the", "a", "an", "and", "or", "of", "in", "to", "for", "with",
             "on", "at", "by", "from", "is", "are", "what", "how", "why", "its"}
    words = re.findall(r"[a-zA-Z]{4,}", brief.lower())
    seen: set[str] = set()
    kws: list[str] = []
    for w in words:
        if w not in stops and w not in seen:
            seen.add(w)
            kws.append(w)
        if len(kws) >= 6:
            break
    questions = [f"What is the current state and trends in '{kw}'?" for kw in kws[:5]]
    if not questions:
        questions = ["What are the key findings from the provided brief?"]
    return PlanOutput(questions=questions)


def _mock_tool_plan(plan: list[str]) -> ToolPlanOutput:
    """Deterministic tool assignment (same logic as pre-upgrade)."""
    assignments: list[ToolPlanEntry] = []
    for q in plan:
        assignments.append(ToolPlanEntry(tool="web_search", query=q))
    for q in plan[:3]:
        assignments.append(ToolPlanEntry(tool="file_search", query=q))
    return ToolPlanOutput(assignments=assignments)


def _mock_findings(evidence: list[dict], plan: list[str]) -> FindingsOutput:
    """Deterministic bullet-point findings (same as pre-upgrade)."""
    lines = ["## Key Findings", ""]
    for i, item in enumerate(evidence[:6], 1):
        excerpt = item.get("excerpt", "")[:120]
        lines.append(f"- **Finding {i}** ({item.get('domain', 'unknown')}): {excerpt}")
    if not evidence:
        lines.append("- No evidence was collected. Human review required.")
    lines += ["", "## Research Questions Addressed", ""]
    for q in plan:
        status = "Partially addressed" if evidence else "No evidence found"
        lines.append(f"- {q} → *{status}*")
    return FindingsOutput(findings="\n".join(lines))


def _mock_report(brief: str, findings: str, evidence: list[dict]) -> ReportOutput:
    """Deterministic report with [N] citations (same as pre-upgrade)."""
    lines = [f"# Research Report\n\n**Brief**: {brief[:200]}\n"]
    lines.append(findings)
    lines.append("\n## Analysis\n")
    for i, ev in enumerate(evidence[:6], 1):
        title = ev.get("title", f"Source {i}")
        excerpt = ev.get("excerpt", "")[:200]
        lines.append(f"### {i}. {title}\n\n{excerpt} [{i}]\n")
    lines.append("\n## References\n")
    for i, ev in enumerate(evidence[:6], 1):
        uri = ev.get("source_uri", f"source-{i}")
        title = ev.get("title", f"Source {i}")
        lines.append(f"[{i}] {title} — <{uri}>")
    if not evidence:
        lines.append("*No references — no evidence was collected.*")
    return ReportOutput(report_markdown="\n".join(lines))


# ── Real LLM caller ───────────────────────────────────────────────────────────

async def _call_real_llm(
    prompt: str,
    model_name: str,
    temperature: float,
    max_tokens: int,
    api_key: str,
    base_url: str,
) -> str:
    """Call a real OpenAI-compatible endpoint and return raw completion text.

    API credentials are passed explicitly so this function never reads from
    ``os.environ`` directly.  The caller is responsible for obtaining them
    from ``settings`` (via ``apps.api.config.get_settings()``).

    Raises ``RuntimeError`` on any network or API error so the caller can
    classify it and fall back to mock.
    """
    try:
        import httpx

        url = base_url.rstrip("/") + "/chat/completions"

        payload = {
            "model": model_name,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {api_key}"},
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
    except Exception as exc:
        raise RuntimeError(f"LLM call failed: {exc}") from exc


# ── Main entry point ──────────────────────────────────────────────────────────

async def llm_call(
    *,
    node_name: str,
    prompt: str,
    output_schema: type[T],
    mock_fn,
    mock_args: tuple = (),
    model_name: str = "mock",
    prompt_version: str = "v0",
    temperature: float = 0.0,
    max_tokens: int = 2048,
    prompt_tokens_hint: int = 0,
) -> tuple[T, dict[str, Any]]:
    """Execute one LLM call and return ``(parsed_output, governance_record)``.

    The governance record is a dict compatible with ``make_llm_record()``.

    Parameters
    ----------
    node_name:
        LangGraph node name — used in governance record.
    prompt:
        Full text prompt sent to the model.
    output_schema:
        Pydantic model class for structured output parsing.
    mock_fn:
        Callable ``(*mock_args) -> output_schema`` — used in mock mode or
        as a fallback when the real LLM returns un-parseable output.
    mock_args:
        Positional arguments forwarded to *mock_fn*.
    model_name:
        Model identifier.  ``"mock"`` activates mock mode.
    prompt_version:
        Version tag for governance records.
    temperature / max_tokens:
        LLM generation parameters (passed to real endpoint; ignored in mock).
    prompt_tokens_hint:
        Approximate token count when a real tokeniser is not available.
    """
    t0 = time.monotonic()
    error_type: str | None = None
    completion_text: str | None = None
    result: T

    if model_name == "mock":
        # ── Mock path ─────────────────────────────────────────────────────
        result = mock_fn(*mock_args)
        # Serialise the mock output so store_full_prompts=True can record it.
        completion_text = result.model_dump_json()
        completion_tokens = sum(
            len(str(v).split())
            for v in result.model_dump().values()
            if isinstance(v, (str, list))
        )
    else:
        # ── Real LLM path ─────────────────────────────────────────────────
        # Credentials come from settings, never from os.environ directly.
        try:
            from apps.api.config import get_settings as _get_settings
            _cfg = _get_settings()
            _api_key = _cfg.dashscope_api_key or _cfg.openai_api_key
            _base_url = _cfg.dashscope_base_url or "https://api.openai.com/v1"
        except Exception:
            raise RuntimeError(
                "LLM config unavailable: set DASHSCOPE_API_KEY (or OPENAI_API_KEY) "
                "and DEFAULT_MODEL_NAME in your .env file"
            )
        try:
            completion_text = await _call_real_llm(
                prompt, model_name, temperature, max_tokens,
                api_key=_api_key, base_url=_base_url,
            )
            # Try to parse JSON from the completion
            # Models typically wrap JSON in ```json ... ``` fences
            raw = completion_text.strip()
            if raw.startswith("```"):
                raw = raw.split("```", 2)[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            parsed_dict = json.loads(raw.strip())
            result = output_schema.model_validate(parsed_dict)
            completion_tokens = len(completion_text.split())
        except Exception as exc:
            # Classify the error by type first, then fall back to message matching.
            msg = str(exc).lower()
            if "timeout" in msg or "timed out" in msg:
                error_type = "timeout"
            elif isinstance(exc, (json.JSONDecodeError, ValidationError)) or \
                    "json" in msg or "validation" in msg or "parse" in msg:
                error_type = "schema_error"
            else:
                error_type = "transport_error"
            # Fall back to mock
            result = mock_fn(*mock_args)
            completion_tokens = 0

    duration_ms = (time.monotonic() - t0) * 1000
    prompt_tokens = prompt_tokens_hint or len(prompt.split())

    # ── Decide whether to persist prompt/completion text ──────────────────
    # Controlled by settings.store_full_prompts (default: False).
    # When True: scrub then store both prompt and (if available) completion.
    # When False: strictly None — no text reaches the DB.
    #
    # storage_was_enabled is recorded per-call so the API can tell clients
    # WHY a text field is null (config off vs call failed vs storage error).
    storage_was_enabled = False
    stored_prompt: str | None = None
    stored_completion: str | None = None
    try:
        from apps.api.config import get_settings as _get_settings2
        _s = _get_settings2()
        storage_was_enabled = bool(_s.store_full_prompts)
        if storage_was_enabled:
            from packages.shared.telemetry import scrub_text
            stored_prompt = scrub_text(prompt, _s.prompt_scrub_fields)
            # completion_text is None when the LLM call failed (transport_error);
            # in that case we deliberately store null for completion and rely on
            # error_type to explain why.  For schema_error the raw (bad) output
            # IS available so it gets stored too.
            stored_completion = (
                scrub_text(completion_text, _s.prompt_scrub_fields)
                if completion_text is not None
                else None
            )
    except (ImportError, ModuleNotFoundError):
        # apps.api.config not on path — offline unit-test isolation; safe to skip.
        pass

    record = make_llm_record(
        node_name=node_name,
        model_name=model_name,
        prompt_version=prompt_version,
        temperature=temperature,
        max_tokens=max_tokens,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        duration_ms=duration_ms,
        error_type=error_type,
        prompt_text=stored_prompt,
        completion_text=stored_completion,
        storage_was_enabled=storage_was_enabled,
    )
    return result, record
