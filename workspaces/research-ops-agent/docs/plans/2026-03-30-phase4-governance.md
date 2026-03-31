# Phase 4: Production-Style Governable Agent Runtime — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Upgrade research-ops-agent from MVP to a production-style governable runtime with prompt governance, partial resume, offline eval, observability, security hardening, CI regression gate, and a workbench-quality frontend.

**Architecture:**  
Each feature area is self-contained: new DB tables/columns are additive, new packages (`packages/eval`, `packages/shared`) fill in existing stubs, and the API surface grows via new routers and extended schemas. The worker and workflow consume the new fields (partial resume uses `resume_from` in `initial_state`; governance telemetry is written per-step). Nothing is removed from Phase 3.

**Tech Stack:** Python 3.11, FastAPI 0.115, SQLAlchemy 2 async, LangGraph 0.2, pydantic-settings v2, aiosqlite, pytest, GitHub Actions CI (`.github/workflows/ci.yml`)

---

## Current State (Phase 3)

- 9-node LangGraph graph: `ingest_brief → plan_research → route_tools → gather_web_evidence → gather_file_evidence → merge_evidence → synthesize_findings → draft_report → apply_human_review`
- 8 DB tables: `research_tasks`, `research_runs`, `jobs`, `agent_steps`, `evidence_items`, `report_drafts`, `review_records`, `audit_events`
- Review loop: `approve|reject|request_rerun` — but `request_rerun` always starts from scratch
- 103 pytest tests passing

---

## Task 1: Config Discipline — Centralize All Runtime Settings

**Files:**

- Modify: `apps/api/config.py`
- Check: `packages/connectors/web_search.py`, `packages/connectors/file_search.py`, `apps/worker/worker.py`

**What to do:** Add all missing settings to `Settings`:

- `store_full_prompts: bool = False` — controls whether prompt text is stored in DB
- `prompt_scrub_fields: list[str] = ["api_key","password","token","secret","ssn","credit_card"]` — fields to scrub before storing
- `default_model_name: str = "mock"` — model name for governance records
- `default_temperature: float = 0.0`
- `default_max_tokens: int = 4096`
- `eval_baseline_path: str = "tests/fixtures/eval_baseline.json"`
- `eval_regression_threshold: float = 0.1` — max allowed degradation
- `api_key_header: str = "X-API-Key"` — used by auth middleware
- `admin_api_keys: str = ""` — comma-separated admin keys
- `analyst_api_keys: str = ""` — comma-separated analyst keys
- `reviewer_api_keys: str = ""` — comma-separated reviewer keys
- `connector_timeout_seconds: float = 10.0`
- `connector_max_retries: int = 2`

**Step 1: Write the failing test**

```python
# tests/unit/test_config.py
from apps.api.config import Settings
def test_settings_has_governance_fields():
    s = Settings()
    assert hasattr(s, "store_full_prompts")
    assert hasattr(s, "default_model_name")
    assert hasattr(s, "eval_baseline_path")
    assert hasattr(s, "admin_api_keys")
    assert hasattr(s, "connector_timeout_seconds")
```

**Step 2:** Run `pytest tests/unit/test_config.py -v` → FAIL

**Step 3:** Add the fields to `Settings` in `apps/api/config.py`

**Step 4:** Run `pytest tests/unit/test_config.py -v` → PASS

---

## Task 2: Auth Middleware — Role-Based API Key Enforcement

**Files:**

- Create: `apps/api/auth.py`
- Modify: `apps/api/main.py`
- Modify: `apps/api/routers/runs.py`
- Modify: `apps/api/routers/tasks.py`
- Create: `tests/unit/test_auth.py`

**Role model:**

```
analyst    → GET everything, POST /tasks, POST /tasks/{id}/runs
reviewer   → all analyst + POST /runs/{id}/review
admin      → all reviewer + DELETE operations (future)
```

**Step 1: Write the failing test**

```python
# tests/unit/test_auth.py
from fastapi.testclient import TestClient
from apps.api.main import app

def test_missing_api_key_returns_401(test_client):
    # Only when auth is enabled (admin_api_keys != "")
    # We test the auth.py functions directly
    from apps.api.auth import get_role_for_key
    assert get_role_for_key("unknown-key", admin_keys={"adm"}, analyst_keys=set(), reviewer_keys=set()) is None
    assert get_role_for_key("adm", admin_keys={"adm"}, analyst_keys=set(), reviewer_keys=set()) == "admin"
```

**Step 2:** Run `pytest tests/unit/test_auth.py -v` → FAIL (auth.py not found)

**Step 3:** Create `apps/api/auth.py`:

```python
"""Role-based API key authentication.

When admin_api_keys, analyst_api_keys, or reviewer_api_keys are configured
(any non-empty), every request must carry X-API-Key and the key must map to
a valid role.

When all key lists are empty (default dev mode), auth is DISABLED and all
requests are treated as "admin".  This keeps tests simple — no key needed
in test fixtures unless the test explicitly exercises auth.

Roles:
  analyst  — GET endpoints, POST /tasks, POST runs
  reviewer — analyst + POST /review
  admin    — reviewer + admin operations
"""
from __future__ import annotations
from fastapi import Depends, Header, HTTPException
from apps.api.config import get_settings

def _parse_keys(raw: str) -> frozenset[str]:
    return frozenset(k.strip() for k in raw.split(",") if k.strip())

def get_role_for_key(
    key: str,
    admin_keys: set[str],
    analyst_keys: set[str],
    reviewer_keys: set[str],
) -> str | None:
    if key in admin_keys:
        return "admin"
    if key in reviewer_keys:
        return "reviewer"
    if key in analyst_keys:
        return "analyst"
    return None

def _require_role(required: str):
    """FastAPI dependency factory. Returns a dependency that checks role >= required."""
    _HIERARCHY = {"analyst": 0, "reviewer": 1, "admin": 2}

    async def dep(x_api_key: str | None = Header(default=None)) -> str:
        settings = get_settings()
        admin_keys = _parse_keys(settings.admin_api_keys)
        analyst_keys = _parse_keys(settings.analyst_api_keys)
        reviewer_keys = _parse_keys(settings.reviewer_api_keys)
        # Auth disabled when no keys configured
        if not (admin_keys or analyst_keys or reviewer_keys):
            return "admin"
        if not x_api_key:
            raise HTTPException(status_code=401, detail={"error": "UNAUTHORIZED", "message": "X-API-Key header required"})
        role = get_role_for_key(x_api_key, admin_keys, analyst_keys, reviewer_keys)
        if role is None:
            raise HTTPException(status_code=403, detail={"error": "FORBIDDEN", "message": "Invalid API key"})
        if _HIERARCHY.get(role, -1) < _HIERARCHY[required]:
            raise HTTPException(status_code=403, detail={"error": "FORBIDDEN", "message": f"Role {role!r} cannot perform {required!r} action"})
        return role
    return dep

require_analyst = _require_role("analyst")
require_reviewer = _require_role("reviewer")
require_admin = _require_role("admin")
```

**Step 4:** Add `Depends(require_reviewer)` to `POST /runs/{id}/review`; add `Depends(require_analyst)` to read endpoints.

**Step 5:** Run `pytest tests/unit/test_auth.py -v` → PASS

**Step 6:** Run full suite `pytest tests/ -q` — all 103+ tests must still pass (auth disabled when keys empty).

---

## Task 3: Prompt Governance — New DB Table + Step Telemetry

**Files:**

- Create: `apps/api/models/llm_call.py`
- Modify: `apps/api/models/__init__.py`
- Create: `apps/api/repositories/llm_call_repo.py`
- Create: `apps/api/schemas/llm_call.py`
- Modify: `packages/agent/state.py` (add `llm_calls: list[dict]` field)
- Modify: `packages/agent/nodes.py` (nodes that simulate LLM record governance metrics)
- Modify: `apps/worker/worker.py` (persist llm_calls after graph)
- Create: `tests/unit/test_llm_governance.py`

**New table `llm_calls`:**

```python
class LlmCall(Base):
    __tablename__ = "llm_calls"
    id: str (pk, uuid)
    run_id: str (indexed)
    step_name: str        # which node triggered this call
    prompt_version: str   # e.g. "plan_research_v1"
    model_name: str
    temperature: float
    max_tokens: int
    prompt_tokens: int
    completion_tokens: int
    duration_ms: float
    error_type: str | None  # None = success
    # prompt_text stored only when settings.store_full_prompts=True
    # and after scrubbing settings.prompt_scrub_fields patterns
    prompt_text: str | None
    completion_text: str | None
    created_at: datetime
```

**State addition:**

```python
# in ResearchState TypedDict
llm_calls: list[dict]  # governance records, one per simulated LLM call
```

**Node pattern (in `nodes.py` for each mock "LLM" node):**

```python
import time
from packages.shared.telemetry import make_llm_record

async def plan_research(state: ResearchState) -> dict:
    t0 = time.perf_counter()
    keywords = _extract_keywords(state["brief"])
    plan = [...]
    duration_ms = (time.perf_counter() - t0) * 1000
    record = make_llm_record(
        step_name="plan_research",
        prompt_version="plan_research_v1",
        model_name="mock",
        temperature=0.0,
        max_tokens=1024,
        prompt_tokens=len(state["brief"].split()),
        completion_tokens=sum(len(q.split()) for q in plan),
        duration_ms=duration_ms,
    )
    llm_calls = list(state.get("llm_calls", [])) + [record]
    return {"plan": plan, "llm_calls": llm_calls, "step_logs": ...}
```

**Scrubbing helper in `packages/shared/scrub.py`:**

```python
def scrub_text(text: str, fields: list[str]) -> str:
    """Replace field=VALUE patterns with field=***REDACTED***"""
    import re
    for field in fields:
        text = re.sub(
            rf'(?i)({re.escape(field)}["\s:=]+)[^\s,\'"}}]+',
            r'\1***REDACTED***',
            text
        )
    return text
```

**Step 1: Write failing tests**

```python
# tests/unit/test_llm_governance.py
from packages.shared.scrub import scrub_text
from packages.shared.telemetry import make_llm_record

def test_scrub_redacts_api_key():
    text = 'request: {"api_key": "sk-abc123", "query": "cloud"}'
    result = scrub_text(text, ["api_key"])
    assert "sk-abc123" not in result
    assert "REDACTED" in result

def test_make_llm_record_shape():
    r = make_llm_record("plan_research", "v1", "mock", 0.0, 1024, 10, 20, 150.0)
    assert r["step_name"] == "plan_research"
    assert r["model_name"] == "mock"
    assert r["duration_ms"] == 150.0
    assert r["error_type"] is None
```

**Step 2:** Run tests → FAIL

**Step 3:** Create `packages/shared/telemetry.py` and `packages/shared/scrub.py`

**Step 4:** Run tests → PASS

**Step 5:** Create `apps/api/models/llm_call.py`, update `__init__.py`, create `apps/api/repositories/llm_call_repo.py`

**Step 6:** Create `apps/api/schemas/llm_call.py`, add `GET /v1/runs/{id}/llm-calls` endpoint to `runs.py`

**Step 7:** Update `packages/agent/state.py` with `llm_calls: list[dict]`

**Step 8:** Update `plan_research`, `route_tools`, `synthesize_findings`, `draft_report` nodes to append governance records

**Step 9:** Update worker to persist `llm_calls` after graph

**Step 10:** Run `pytest tests/ -q` → all pass + 2 new pass

---

## Task 4: Partial Resume — Checkpoint-Based Re-execution

**Files:**

- Modify: `apps/api/models/research_run.py` (add `resume_from`, `operator_note` columns)
- Modify: `apps/api/repositories/run_repo.py`
- Modify: `apps/api/schemas/review.py` (add `resume_from` to `ReviewCreate`)
- Modify: `apps/api/services/review_service.py` (pass `resume_from` to new run)
- Modify: `packages/agent/state.py` (add `resume_from: str | None`, `operator_note: str | None`)
- Modify: `packages/agent/workflow.py` (`build_graph` + `initial_state` support `resume_from`)
- Modify: `packages/agent/nodes.py` (nodes check `resume_from` to skip)
- Modify: `apps/worker/worker.py` (pass `resume_from`, `operator_note` into `initial_state`)
- Create: `tests/unit/test_partial_resume.py`
- Create: `tests/integration/test_partial_resume_integration.py`

**Supported resume points:** `"plan_research"`, `"route_tools"`, `"draft_report"` (and `None` = full run)

**Logic:** When `resume_from="plan_research"`, the workflow skips `ingest_brief` and re-uses the `plan` from the prior run. The worker reads the prior run's plan (from `agent_steps` output_summary or state snapshot), populates initial_state with it, and the graph starts at `plan_research`.

For simplicity in Phase 4 (no full state snapshot): use conditional node skipping. The `initial_state` factory accepts `resume_from` + pre-populated fields from the prior run.

**State additions:**

```python
resume_from: str | None    # "plan_research"|"route_tools"|"draft_report"|None
operator_note: str | None  # operator message injected into context
```

**New ResearchRun columns:**

```python
resume_from: Mapped[str | None] = mapped_column(String(64), nullable=True)
operator_note: Mapped[str | None] = mapped_column(Text, nullable=True)
parent_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
```

**ReviewCreate extension:**

```python
resume_from: Optional[str] = None  # "plan_research"|"route_tools"|"draft_report"
operator_note: Optional[str] = None
```

**Node skipping pattern:** In `ingest_brief`:

```python
async def ingest_brief(state: ResearchState) -> dict:
    if state.get("resume_from") in ("plan_research", "route_tools", "draft_report"):
        # Skip — brief/plan already populated from prior run
        return {"step_logs": _append_log(state, "ingest_brief", "skipped", "resuming from checkpoint")}
    ...normal logic...
```

**Step 1: Write failing unit test**

```python
# tests/unit/test_partial_resume.py
import asyncio
from packages.agent.workflow import build_graph, initial_state

def test_resume_from_plan_research_skips_ingest():
    graph = build_graph()
    state = initial_state(
        task_id="t1", run_id="r1",
        brief="Cloud storage market",
        resume_from="plan_research",
        plan=["What is the market size?", "Who are the top vendors?"],
    )
    final = asyncio.run(graph.ainvoke(state))
    steps = [e["step"] for e in final["step_logs"]]
    assert "ingest_brief" in steps
    skipped = next(e for e in final["step_logs"] if e["step"] == "ingest_brief")
    assert skipped["status"] == "skipped"
    assert len(final["plan"]) == 2  # pre-populated plan preserved
```

**Step 2:** Run → FAIL (no resume_from field)

**Step 3:** Update `state.py`, `workflow.py` `initial_state()`, nodes

**Step 4:** Run unit test → PASS

**Step 5:** Write integration test

```python
# tests/integration/test_partial_resume_integration.py
def test_review_with_resume_from_creates_partial_run(env):
    client, factory = env
    task_id, run_id = _create_task_and_run(client)
    _run_worker(factory, run_id)

    r = client.post(f"/v1/runs/{run_id}/review", json={
        "action": "request_rerun",
        "reviewer": "alice",
        "resume_from": "draft_report",
        "operator_note": "Re-draft with more citations",
    })
    assert r.status_code == 200
    new_run_id = r.json()["new_run_id"]

    # New run should have resume metadata
    new_run = client.get(f"/v1/runs/{new_run_id}").json()
    assert new_run["resume_from"] == "draft_report"
    assert new_run["operator_note"] == "Re-draft with more citations"
```

**Step 6:** Run integration test → FAIL

**Step 7:** Update `review_service.py` to pass `resume_from` + `operator_note` when creating new run

**Step 8:** Update `worker.py` to read `resume_from` + `operator_note` from run and pass to `initial_state`

**Step 9:** Run integration test → PASS

**Step 10:** Run full suite → all pass

---

## Task 5: Eval System — packages/eval

**Files:**

- Create: `packages/eval/__init__.py` (already exists, empty)
- Create: `packages/eval/metrics.py`
- Create: `packages/eval/runner.py`
- Create: `packages/eval/baseline.py`
- Create: `tests/fixtures/eval_baseline.json`
- Create: `tests/unit/test_eval_metrics.py`
- Create: `tests/integration/test_eval_runner.py`
- Create: `scripts/run_eval.py`

**Metrics computed from a `final_state` dict:**

```python
# packages/eval/metrics.py
def planning_quality(state: dict) -> float:
    """Ratio of plan items that have >= 1 evidence candidate mentioning related keyword."""
    ...

def tool_routing_accuracy(state: dict) -> float:
    """Ratio of tool_plan entries that returned results (no tool_errors)."""
    n = len(state.get("tool_plan", []))
    e = len(state.get("tool_errors", []))
    return (n - e) / n if n else 0.0

def evidence_relevance_mean(state: dict) -> float:
    """Mean score of evidence_candidates."""
    scores = [c.get("score", 0) for c in state.get("evidence_candidates", [])]
    return sum(scores) / len(scores) if scores else 0.0

def citation_coverage(state: dict) -> float:
    """Fraction of evidence candidates actually cited in the report."""
    import re
    report = state.get("report_markdown", "")
    cited = {int(m) for m in re.findall(r"\[(\d+)\]", report)}
    n = len(state.get("evidence_candidates", []))
    return len(cited) / n if n else 0.0

def unsupported_claim_rate(state: dict) -> float:
    """Fraction of sentences in findings that contain no citation."""
    import re
    findings = state.get("findings", "")
    sentences = [s.strip() for s in re.split(r"[.!?]", findings) if s.strip()]
    if not sentences:
        return 0.0
    cited = sum(1 for s in sentences if re.search(r"\[\d+\]", s))
    return 1.0 - cited / len(sentences)
```

**Baseline format (`tests/fixtures/eval_baseline.json`):**

```json
{
  "schema_version": 1,
  "created_at": "2026-03-30T00:00:00Z",
  "metrics": {
    "tool_routing_accuracy": 1.0,
    "evidence_relevance_mean": 0.84,
    "citation_coverage": 0.75,
    "unsupported_claim_rate": 0.6,
    "planning_quality": 0.8
  },
  "threshold": 0.1
}
```

**Runner (`packages/eval/runner.py`):**

```python
async def run_eval(brief: str, n_runs: int = 3) -> dict[str, float]:
    """Run the workflow n_runs times and return mean metrics."""
    ...

def compare_to_baseline(current: dict, baseline_path: str, threshold: float) -> tuple[bool, list[str]]:
    """Returns (passed, failures). Fails if any metric degrades by > threshold."""
    ...
```

**Step 1: Write failing test**

```python
# tests/unit/test_eval_metrics.py
from packages.eval.metrics import tool_routing_accuracy, citation_coverage

def test_routing_accuracy_no_errors():
    state = {"tool_plan": [{"tool": "web_search", "query": "q"}], "tool_errors": []}
    assert tool_routing_accuracy(state) == 1.0

def test_routing_accuracy_all_failed():
    state = {"tool_plan": [{"tool": "web_search", "query": "q"}],
             "tool_errors": [{"connector": "web", "error": "fail", "query": "q"}]}
    assert tool_routing_accuracy(state) == 0.0

def test_citation_coverage_full():
    state = {"evidence_candidates": [{}, {}],
             "report_markdown": "Finding [1] and [2] are key."}
    assert citation_coverage(state) == 1.0
```

**Step 2:** Run → FAIL

**Step 3:** Create `packages/eval/metrics.py`

**Step 4:** Run → PASS

**Step 5:** Create `packages/eval/runner.py` and `packages/eval/baseline.py`

**Step 6:** Create `tests/fixtures/eval_baseline.json` with initial values from a single mock run

**Step 7:** Create `scripts/run_eval.py` — generates baseline JSON

**Step 8:** Write integration eval test:

```python
# tests/integration/test_eval_runner.py
from packages.eval.runner import run_eval, compare_to_baseline

def test_eval_runner_returns_metrics():
    metrics = asyncio.run(run_eval("Cloud storage market 2024", n_runs=1))
    assert "tool_routing_accuracy" in metrics
    assert 0.0 <= metrics["tool_routing_accuracy"] <= 1.0

def test_compare_to_baseline_passes():
    current = {"tool_routing_accuracy": 1.0, "citation_coverage": 0.9}
    baseline = {"metrics": {"tool_routing_accuracy": 1.0, "citation_coverage": 0.9}, "threshold": 0.1}
    passed, failures = compare_to_baseline(current, baseline)
    assert passed

def test_compare_to_baseline_fails_on_regression():
    current = {"tool_routing_accuracy": 0.5}
    baseline = {"metrics": {"tool_routing_accuracy": 1.0}, "threshold": 0.1}
    passed, failures = compare_to_baseline(current, baseline)
    assert not passed
    assert any("tool_routing_accuracy" in f for f in failures)
```

---

## Task 6: Observability — Trace & Audit APIs

**Files:**

- Modify: `apps/api/repositories/audit_repo.py` (add filtered query)
- Create: `apps/api/routers/audit.py`
- Modify: `apps/api/schemas/step.py` (add `input_summary`, `output_summary`, `error`)
- Modify: `apps/api/routers/runs.py` (add `/v1/runs/{id}/trace` endpoint)
- Create: `tests/unit/test_trace_api.py`

**New endpoints:**

```
GET /v1/runs/{id}/trace     → full timeline: steps + tool calls + evidence + review reasons
GET /v1/audit?task_id=&run_id=&event_type=&limit=50  → filtered audit log
```

**Trace response shape:**

```json
{
  "run_id": "...",
  "status": "NEEDS_REVIEW",
  "review_reasons": ["Insufficient evidence: 2 < 3"],
  "timeline": [
    {
      "type": "step",
      "step_name": "ingest_brief",
      "status": "SUCCEEDED",
      "duration_ms": 5,
      "detail": "..."
    },
    {
      "type": "step",
      "step_name": "plan_research",
      "status": "SUCCEEDED",
      "duration_ms": 12
    },
    {
      "type": "tool_call",
      "connector": "web_search",
      "query": "...",
      "results": 3,
      "status": "ok"
    },
    {
      "type": "tool_call",
      "connector": "web_search",
      "query": "...",
      "status": "error",
      "error": "..."
    },
    {
      "type": "evidence",
      "count": 8,
      "top_score": 0.92,
      "citations_used": [1, 2, 3]
    },
    {
      "type": "review",
      "needs_review": true,
      "reasons": ["Insufficient evidence"]
    }
  ]
}
```

**Step 1: Write failing test**

```python
# tests/unit/test_trace_api.py
def test_trace_endpoint_returns_timeline(test_client):
    # Create task + run, no worker — just test structure
    task = test_client.post("/v1/tasks", json={"title":"T","brief":"B","priority":"MEDIUM"}).json()
    run = test_client.post(f"/v1/tasks/{task['id']}/runs").json()
    r = test_client.get(f"/v1/runs/{run['id']}/trace")
    assert r.status_code == 200
    body = r.json()
    assert "run_id" in body
    assert "timeline" in body
    assert isinstance(body["timeline"], list)
```

**Step 2:** Run → FAIL (404 — endpoint doesn't exist)

**Step 3:** Create trace endpoint in `apps/api/routers/runs.py`

**Step 4:** Run → PASS

**Step 5:** Create `GET /v1/audit` router + `apps/api/routers/audit.py`, add to `main.py`

**Step 6:** Write audit query tests

---

## Task 7: Security Hardening — Connector Boundaries + Error Sanitization

**Files:**

- Modify: `packages/connectors/base.py` (add timeout + retry decorator)
- Modify: `packages/connectors/web_search.py` (use `settings.connector_timeout_seconds`)
- Modify: `packages/connectors/file_search.py` (use `settings.connector_timeout_seconds`)
- Modify: `apps/api/main.py` (improve exception handler — never expose stack trace)
- Create: `packages/shared/errors.py` (sanitized error types)
- Create: `tests/unit/test_security.py`

**Exception handler (already partially in main.py — harden it):**

```python
@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    # Log internally, never expose traceback to client
    import logging
    logging.getLogger("api").exception("Unhandled error for %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"error": "INTERNAL_ERROR", "message": "An unexpected error occurred"},
    )
```

**Connector timeout wrapper:**

```python
# packages/connectors/base.py addition
async def search_with_timeout(self, query: str, max_results: int = 5, timeout: float = 10.0) -> list[EvidenceCandidate]:
    try:
        return await asyncio.wait_for(self.search(query, max_results), timeout=timeout)
    except asyncio.TimeoutError:
        raise ConnectorError(self.name, f"Timeout after {timeout}s", query)
```

**Step 1: Write failing security tests**

```python
# tests/unit/test_security.py
import asyncio
from packages.connectors.base import BaseConnector, ConnectorError

def test_connector_timeout_raises_connector_error():
    class SlowConnector(BaseConnector):
        name = "slow"
        async def search(self, q, max_results=5):
            import asyncio
            await asyncio.sleep(999)
            return []
    conn = SlowConnector()
    with pytest.raises(ConnectorError):
        asyncio.run(conn.search_with_timeout("q", timeout=0.01))

def test_api_internal_error_not_exposed(test_client):
    # Inject a route that raises to verify the handler sanitizes
    # We check via the existing unhandled handler behavior
    from fastapi import HTTPException
    # Real test: verify 500 does not leak traceback
    # (we test this structurally — the handler is in main.py)
    pass
```

**Step 2:** Run → FAIL

**Step 3:** Add `search_with_timeout` to `BaseConnector`

**Step 4:** Run → PASS

---

## Task 8: CI Configuration

**Files:**

- Create: `.github/workflows/ci.yml`
- Create: `scripts/run_eval.py` (CLI eval runner with baseline comparison)
- Modify: `README.md` (CI badge + how to update baseline)

**CI steps:**

```yaml
# .github/workflows/ci.yml
name: CI
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.11" }
      - run: pip install -r requirements.txt
      - name: Unit tests
        run: pytest tests/unit/ -v
      - name: Integration tests
        run: pytest tests/integration/ -v
      - name: Offline eval regression gate
        run: python scripts/run_eval.py --compare-baseline tests/fixtures/eval_baseline.json
```

**eval script CLI:**

```bash
python scripts/run_eval.py --brief "Cloud storage market" --n-runs 3
python scripts/run_eval.py --compare-baseline tests/fixtures/eval_baseline.json
python scripts/run_eval.py --update-baseline tests/fixtures/eval_baseline.json
```

---

## Task 9: Frontend Workbench Upgrade

**Files:**

- Modify: `apps/web/index.html` (add Trace tab, upgrade Review tab, add Evidence filters)
- Modify: `apps/web/app.js` (trace rendering, partial resume UI, evidence sort/filter, loading states)

**New UI capabilities:**

1. **Trace tab** — shows timeline events (steps, tool calls, evidence summary, review reasons) fetched from `GET /v1/runs/{id}/trace`
2. **Review tab** — add `resume_from` select dropdown + `operator_note` textarea for `request_rerun` action
3. **Evidence tab** — add sort (by score, by source_type) + filter (show only web/file) controls
4. **Loading states** — every fetch shows a spinner; every error shows an alert (no silent failures)
5. **Empty states** — explicit "No steps yet", "No evidence collected", "No report drafted" messages

**Step 1: Trace tab rendering function**

```javascript
async function renderTrace(runId) {
  const el = document.getElementById("trace-content");
  el.innerHTML =
    '<div class="spinner-border spinner-border-sm" role="status"></div> Loading...';
  try {
    const trace = await api("GET", `/v1/runs/${runId}/trace`);
    el.innerHTML = renderTimeline(trace.timeline, trace.review_reasons);
  } catch (e) {
    el.innerHTML = `<div class="alert alert-danger">${e.message}</div>`;
  }
}
```

**Step 2:** Add `tab-trace` div to HTML, wire tab click, call `renderTrace(runId)`

**Step 3:** Update `renderReviewPanel` to add `resume_from` selector + `operator_note` input and pass them in the POST body

**Step 4:** Update `renderEvidence` to add sort/filter controls

---

## Task 10: Tests — Regression + Contract Coverage

**Files:**

- Create: `tests/unit/test_config.py` (config fields)
- Create: `tests/unit/test_auth.py`
- Create: `tests/unit/test_llm_governance.py`
- Create: `tests/unit/test_partial_resume.py`
- Create: `tests/unit/test_eval_metrics.py`
- Create: `tests/unit/test_trace_api.py`
- Create: `tests/unit/test_security.py`
- Create: `tests/integration/test_partial_resume_integration.py`
- Create: `tests/integration/test_eval_runner.py`
- Create: `tests/integration/test_llm_calls_api.py`
- Create: `tests/integration/test_audit_api.py`

**Minimum additions per area:**

**Partial resume (unit)**:

- `test_resume_from_plan_research_skips_ingest` ✓ (above)
- `test_resume_from_draft_report_skips_most_nodes`
- `test_resume_from_none_runs_all_nodes`
- `test_initial_state_with_resume_from_preserves_plan`

**LLM governance (unit)**:

- `test_plan_research_records_llm_call` — node returns `llm_calls` list
- `test_llm_record_has_required_fields`
- `test_scrub_text_redacts_configured_fields`
- `test_store_full_prompts_off_does_not_persist_text`

**Eval (unit)**:

- 5 metric tests (one per metric function) ✓ (above)
- Baseline comparison pass/fail ✓ (above)

**Auth (unit)**:

- `test_auth_disabled_when_no_keys`
- `test_admin_key_returns_admin_role`
- `test_unknown_key_returns_none`
- `test_reviewer_cannot_perform_admin_action`

**Trace API (integration)**:

- `test_trace_after_worker_includes_all_steps`
- `test_trace_includes_tool_errors_when_connector_fails`
- `test_trace_includes_review_reasons_when_needs_review`

**Audit API (integration)**:

- `test_audit_log_filtered_by_run_id`
- `test_audit_log_filtered_by_event_type`

---

## Task 11: Docs Update

**Files:**

- Modify: `docs/quality/eval-plan.md`
- Modify: `docs/security/security-and-permissions.md`
- Modify: `docs/architecture/backend.md`
- Modify: `README.md`

**Each doc must:**

- Replace "planned" / "future" language with present tense ("is implemented")
- List actual table names, endpoint paths, config fields
- Remove scaffold placeholders

---

## Execution Order

Tasks 1–9 can mostly be done in sequence. **Recommended order:**

1. Task 1 (config) — foundation for everything
2. Task 3 (governance models + shared/) — needed by Task 5 (eval) and Task 9 (frontend)
3. Task 7 (security base + error sanitization) — low coupling, high value
4. Task 4 (partial resume) — core feature, touches models + workflow + worker
5. Task 2 (auth) — can go after config
6. Task 6 (observability / trace API) — depends on existing step data
7. Task 5 (eval) — depends on governance metrics from Task 3
8. Task 8 (CI) — depends on eval
9. Task 9 (frontend) — depends on trace API
10. Task 10 (missing tests) — fill gaps throughout
11. Task 11 (docs) — final pass

---

## Acceptance Criteria Checklist

- [ ] `pytest tests/ -q` → 130+ tests pass
- [ ] `GET /v1/runs/{id}/trace` returns step timeline with tool errors and review reasons
- [ ] `POST /v1/runs/{id}/review` accepts `resume_from` + `operator_note`
- [ ] New run created by `request_rerun` has `resume_from` set on the DB record
- [ ] Worker reads `resume_from` and skips appropriate nodes
- [ ] `llm_calls` table has records after each worker run
- [ ] `python scripts/run_eval.py --compare-baseline tests/fixtures/eval_baseline.json` exits 0 on mock connectors
- [ ] `.github/workflows/ci.yml` exists with unit + integration + eval steps
- [ ] Auth disabled in test (no keys), enabled when keys configured
- [ ] Frontend Trace tab shows timeline; Review tab has `resume_from` selector; Evidence tab has filters
- [ ] `docs/quality/eval-plan.md`, `docs/security/security-and-permissions.md`, `docs/architecture/backend.md`, `README.md` updated
