# Phase 4 — Quality Infra & Engineering Closure

> **Status: COMPLETED** — All 10 tasks implemented. 143/143 tests passing.

**Goal:** Transform the project from "working Phase 3 pipeline" to "demonstrable portfolio system" by closing the Eval, Audit, Observability, Security, and deployment gaps.

**Architecture:** Offline EvalRunner using JSONL fixture cases + online EvalResult table populated after each pipeline run. Audit query endpoint with role-gating. Input sanitizer at workflow boundary. Docker Compose for one-command startup.

**Tech Stack:** FastAPI, SQLAlchemy async, LangGraph, ChromaDB, SQLite (dev), Next.js, Docker Compose

**PYTHONPATH:** `apps/api:packages:apps/worker` (relative to workspace root). Tests run from `apps/api/`.

**Completion summary:**

| Task                                          | Status | Notes                                                                  |
| --------------------------------------------- | ------ | ---------------------------------------------------------------------- |
| Task 1 — EvalResult Model + Repo              | ✅     | `apps/api/models/eval_result.py`, `apps/api/repositories/eval_repo.py` |
| Task 2 — record_eval_signal + Worker          | ✅     | `packages/agent/workflow.py`, `apps/worker/agent_worker.py`            |
| Task 3 — EvalRunner + 15 fixture cases        | ✅     | `packages/eval/` (runner, cases, metrics); `fixtures/cases.jsonl`      |
| Task 4 — Real /eval/summary + /admin/settings | ✅     | Both endpoints live, role-gated                                        |
| Task 5 — Audit Query Endpoint                 | ✅     | `GET /api/v1/audit` with 6 filter params                               |
| Task 6 — Security Hardening                   | ✅     | sanitize.py, global 500 handler, role tightening                       |
| Task 7 — Frontend Eval Dashboard + Audit Log  | ✅     | `apps/web/src/app/console/eval/` + `audit/`                            |
| Task 8 — Docker Compose + .env.example        | ✅     | `docker-compose.yml`, `apps/api/Dockerfile`                            |
| Task 9 — Phase 4 Tests (48 new tests)         | ✅     | 95→143 tests total, all passing                                        |
| Task 10 — Documentation Updates               | ✅     | eval-plan, observability, security, api-contract, README               |

---

## Task 1 — EvalResult Model + Repository

**Files:**

- Create: `apps/api/models/eval_result.py`
- Modify: `apps/api/models/__init__.py`
- Create: `apps/api/repositories/eval_repo.py`

**Purpose:** Store one row per agent pipeline run capturing route, retrieval, draft, and decision metrics for postmortem analysis and regression comparison.

**Schema:**

```
eval_results:
  id               String(36) PK
  run_id           String(36) nullable indexed
  ticket_id        String(36) nullable indexed
  predicted_category  String(64) nullable
  predicted_sub_category String(64) nullable
  classify_confidence  Float nullable
  retrieval_quality   String(20) nullable  -- good/acceptable/poor/empty
  chunks_retrieved    Integer nullable
  max_similarity      Float nullable
  draft_type          String(20) nullable  -- llm/template/stub
  draft_char_count    Integer nullable
  citation_count      Integer nullable
  risk_flags          Text nullable        -- JSON array
  policy_flags        Text nullable        -- JSON array
  hitl_triggered      Boolean nullable
  hitl_reason         String(64) nullable
  operator_action     String(16) nullable  -- set after review
  operator_edited     Boolean nullable     -- set after review
  created_at          DateTime TZ
```

---

## Task 2 — record_eval_signal + Worker Persistence

**Files:**

- Modify: `packages/agent/workflow.py` (record_eval_signal node)
- Modify: `apps/worker/agent_worker.py` (persist EvalResult after pipeline)

**Purpose:** `record_eval_signal` collects metrics from final state and stores them in `state["eval_signal"]` dict. Worker reads this dict and writes to `eval_results` table.

---

## Task 3 — EvalRunner Package + Fixture Dataset

**Files:**

- Create: `packages/eval/__init__.py`
- Create: `packages/eval/cases.py` -- CaseLoader
- Create: `packages/eval/runner.py` -- EvalRunner
- Create: `packages/eval/metrics.py` -- metric aggregation
- Create: `packages/eval/fixtures/cases.jsonl` -- 15 test cases

**Offline eval case format:**

```json
{
  "id": "case_001",
  "category": "route",
  "input": { "subject": "...", "body": "...", "customer_email": "test@t.com" },
  "expected": { "category": "billing", "hitl_triggered": false }
}
```

**Case categories (3 each):** route, risk, retrieval, draft, hitl_required

**Metrics computed by runner:**

- `route_accuracy`: predicted_category == expected.category
- `hitl_recall`: hitl_triggered == true when expected.hitl_triggered == true
- `hitl_precision`: no false positives (hitl when not needed)
- `retrieval_hit_rate`: retrieval_quality in {"good","acceptable"} for non-empty expected
- `draft_has_content`: draft_char_count > 50

---

## Task 4 — Real /eval/summary + /admin/settings

**Files:**

- Modify: `apps/api/routers/eval_.py`
- Modify: `apps/api/routers/admin.py`
- Create: `apps/api/schemas/eval_.py`

**eval/summary:** Returns aggregate metrics from `eval_results` table.
Query params: `?from_date=&to_date=`; role: manager or admin.

**admin/settings GET:** Returns current Settings values.
**admin/settings PATCH:** Allows updating `hitl_confidence_threshold` and `query_rewrite_max_attempts`.
Note: updates the cached settings singleton; not persisted across restarts (MVP).

---

## Task 5 — Audit Query Endpoint

**Files:**

- Create: `apps/api/repositories/audit_repo.py`
- Create: `apps/api/routers/audit.py`
- Modify: `apps/api/main.py` (register audit router + global error handler)

**Endpoint:** `GET /api/v1/audit`
Query params: `?ticket_id=&actor=&action=&from_date=&to_date=&offset=0&limit=50`
Role: manager or admin
Response: `{"items": [...], "total": N, "offset": 0, "limit": 50}`

---

## Task 6 — Security Hardening

**Files:**

- Create: `packages/agent/sanitize.py`
- Modify: `packages/agent/workflow.py` (apply sanitizer in ingest_ticket)
- Modify: `apps/api/main.py` (global exception handler — no stack traces)
- Modify: `apps/api/routers/reviews.py` (require operator/reviewer/admin, not any-auth)

**sanitize_input(text) → (cleaned, warnings):**

- Truncate to 10,000 chars (flag input_truncated)
- Strip null bytes
- Flag possible_injection_detected for: `<script`, `ignore previous instructions`, `{{...}}`, `system:` patterns
- Returns cleaned text + list of warnings (stored in state, used in policy_check)

**Exception handler:** 500 response with `{"detail": {"error": "INTERNAL_ERROR", "message": "An unexpected error occurred."}}`. Logs full traceback server-side.

---

## Task 7 — Frontend: Eval Dashboard + Audit Log + Sidebar

**Files:**

- Create: `apps/web/src/app/console/eval/page.tsx`
- Create: `apps/web/src/app/console/audit/page.tsx`
- Modify: `apps/web/src/lib/api.ts` (evalApi, auditApi types)
- Modify: `apps/web/src/components/layout/Sidebar.tsx` (add Audit link)

**Eval Dashboard:** Summary cards (total runs, hitl_rate, avg_confidence) + category distribution table + retrieval quality breakdown.

**Audit Log:** Filterable table (action, actor, ticket_id, timestamp). Click expands detail JSON. Filter by action type and date range.

---

## Task 8 — Docker Compose + .env.example

**Files:**

- Create: `docker-compose.yml` (workspace root)
- Create: `apps/api/Dockerfile`
- Create: `.env.example` (workspace root)

**Services:** api (port 8000) + web (port 3000). SQLite volume mount.

---

## Task 9 — Phase 4 Tests (~35 new tests)

**Files:**

- Create: `apps/api/tests/unit/test_eval_runner.py` (~8 tests)
- Create: `apps/api/tests/unit/test_sanitize.py` (~6 tests)
- Create: `apps/api/tests/api/test_eval.py` (~6 tests)
- Create: `apps/api/tests/api/test_audit_endpoint.py` (~6 tests)
- Create: `apps/api/tests/api/test_permissions.py` (~10 tests)
- Create: `apps/api/tests/api/test_error_handling.py` (~5 tests)

---

## Task 10 — Documentation Updates

**Files:**

- `docs/quality/eval-plan.md` — update: actual runner design, fixture format, metrics
- `docs/quality/observability.md` — update: current layer state, what's real vs planned
- `docs/security/security-and-permissions.md` — update: actual permission matrix, sanitizer
- `README.md` — complete rewrite: setup, run, test, architecture summary

---

## Verification Commands

```bash
# From apps/api/
py -m pytest tests/ -q            # must show ~130 passed, 0 failed
py -m pytest tests/ -q --tb=short  # see any errors

# Smoke test API (requires uvicorn running)
curl -H "X-API-Key: $API_KEY" http://localhost:8000/api/v1/audit
curl -H "X-API-Key: $API_KEY" http://localhost:8000/api/v1/eval/summary
curl http://localhost:8000/health
```
