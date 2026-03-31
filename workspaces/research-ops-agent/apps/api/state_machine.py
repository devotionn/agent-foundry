"""State machine — authoritative definitions for task, run, and draft status transitions.

All allowed transitions are declared here.  Nothing else in the codebase may
hard-code status strings or decide which states are "terminal".

State diagrams
--------------

  Task
  -----
    PENDING  ──enqueue run──►  IN_PROGRESS
                                │
              ┌─────────────────┼──────────────────────┐
              ▼                 ▼                       ▼
          COMPLETED           FAILED               CANCELLED
          (approve)           (reject)         (manual only)

  Run
  ----
    QUEUED ──worker──► RUNNING ──► NEEDS_REVIEW ──review──► SUCCEEDED | FAILED
                            └────────────────────────────►  SUCCEEDED | FAILED
                            └─(error)────────────────────►  FAILED
                            └─(new rerun)────────────────►  CANCELLED

  Draft (ReportDraft)
  --------------------
    DRAFT ──approve──► APPROVED
    DRAFT ──reject───► REJECTED

Review action → entity transitions
------------------------------------
  approve        run: NEEDS_REVIEW → SUCCEEDED
                 draft:       DRAFT → APPROVED
                 task:          any → COMPLETED

  reject         run: NEEDS_REVIEW → FAILED
                 draft:       DRAFT → REJECTED
                 task:          any → FAILED

  request_rerun  run:  NEEDS_REVIEW | FAILED → CANCELLED
                 (new run created: QUEUED)
                 task:          any → IN_PROGRESS  (kept alive)
"""
from __future__ import annotations

from fastapi import HTTPException

# ── Terminal states (no further transitions allowed after reaching these) ─────

TASK_TERMINAL: frozenset[str] = frozenset({"COMPLETED", "FAILED", "CANCELLED"})
RUN_TERMINAL: frozenset[str] = frozenset({"SUCCEEDED", "FAILED", "CANCELLED"})
DRAFT_TERMINAL: frozenset[str] = frozenset({"APPROVED", "REJECTED"})

# ── Valid run states per review action ────────────────────────────────────────

#   approve / reject  → only meaningful while the run is awaiting review
#   request_rerun     → also allowed from FAILED (retry a broken run)
REVIEW_ALLOWED_STATUSES: dict[str, frozenset[str]] = {
    "approve":       frozenset({"NEEDS_REVIEW"}),
    "reject":        frozenset({"NEEDS_REVIEW"}),
    "request_rerun": frozenset({"NEEDS_REVIEW", "FAILED"}),
}

# ── Task status after a review action ─────────────────────────────────────────

TASK_STATUS_AFTER_REVIEW: dict[str, str] = {
    "approve":       "COMPLETED",
    "reject":        "FAILED",
    "request_rerun": "IN_PROGRESS",
}

# ── Run status after a review action ──────────────────────────────────────────

RUN_STATUS_AFTER_REVIEW: dict[str, str] = {
    "approve":       "SUCCEEDED",
    "reject":        "FAILED",
    "request_rerun": "CANCELLED",
}

# ── Draft status after a review action (when a draft exists) ──────────────────

DRAFT_STATUS_AFTER_REVIEW: dict[str, str] = {
    "approve": "APPROVED",
    "reject":  "REJECTED",
    # request_rerun leaves the existing draft as-is
}


def assert_run_reviewable(run_status: str, action: str) -> None:
    """Raise ``HTTPException(409)`` if *run_status* is not valid for *action*.

    Call this at the top of ReviewService.submit() before making any mutations.
    """
    allowed = REVIEW_ALLOWED_STATUSES.get(action)
    if allowed is None:
        # Unknown action — schema validation should have caught this first (422)
        raise HTTPException(
            status_code=422,
            detail={
                "error": "INVALID_ACTION",
                "message": f"Unknown review action {action!r}. "
                           f"Valid actions: {sorted(REVIEW_ALLOWED_STATUSES)}",
            },
        )
    if run_status not in allowed:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "INVALID_STATE",
                "message": (
                    f"Action '{action}' requires run status to be one of "
                    f"{sorted(allowed)}, but current status is '{run_status}'."
                ),
            },
        )
