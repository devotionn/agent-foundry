"""Unit tests for the state machine and ReviewService guard logic.

These tests verify the *rules* — they do not exercise the DB layer.
DB-integrated behaviour is covered in tests/integration/.
"""
from __future__ import annotations

import pytest
from fastapi import HTTPException

from apps.api import state_machine
from apps.api.state_machine import (
    DRAFT_STATUS_AFTER_REVIEW,
    DRAFT_TERMINAL,
    REVIEW_ALLOWED_STATUSES,
    RUN_STATUS_AFTER_REVIEW,
    RUN_TERMINAL,
    TASK_STATUS_AFTER_REVIEW,
    TASK_TERMINAL,
    assert_run_reviewable,
)


# ─────────────────────────────────────────────────────────────────────────────
# Terminal state sets
# ─────────────────────────────────────────────────────────────────────────────


class TestTerminalSets:
    def test_task_terminal_contains_expected_states(self):
        assert TASK_TERMINAL == frozenset({"COMPLETED", "FAILED", "CANCELLED"})

    def test_run_terminal_contains_expected_states(self):
        assert RUN_TERMINAL == frozenset({"SUCCEEDED", "FAILED", "CANCELLED"})

    def test_draft_terminal_contains_expected_states(self):
        assert DRAFT_TERMINAL == frozenset({"APPROVED", "REJECTED"})

    def test_needs_review_is_not_run_terminal(self):
        """NEEDS_REVIEW is a pause state, not terminal — it awaits operator action."""
        assert "NEEDS_REVIEW" not in RUN_TERMINAL

    def test_in_progress_is_not_task_terminal(self):
        assert "IN_PROGRESS" not in TASK_TERMINAL

    def test_draft_is_not_draft_terminal(self):
        assert "DRAFT" not in DRAFT_TERMINAL


# ─────────────────────────────────────────────────────────────────────────────
# Per-action allowed run states
# ─────────────────────────────────────────────────────────────────────────────


class TestReviewAllowedStatuses:
    def test_approve_only_allowed_from_needs_review(self):
        assert REVIEW_ALLOWED_STATUSES["approve"] == frozenset({"NEEDS_REVIEW"})

    def test_reject_only_allowed_from_needs_review(self):
        assert REVIEW_ALLOWED_STATUSES["reject"] == frozenset({"NEEDS_REVIEW"})

    def test_request_rerun_allowed_from_needs_review_and_failed(self):
        assert REVIEW_ALLOWED_STATUSES["request_rerun"] == frozenset({"NEEDS_REVIEW", "FAILED"})

    def test_approve_not_allowed_from_succeeded(self):
        """Cannot re-approve an already-SUCCEEDED run."""
        with pytest.raises(HTTPException) as exc:
            assert_run_reviewable("SUCCEEDED", "approve")
        assert exc.value.status_code == 409

    def test_approve_not_allowed_from_failed(self):
        with pytest.raises(HTTPException) as exc:
            assert_run_reviewable("FAILED", "approve")
        assert exc.value.status_code == 409

    def test_approve_not_allowed_from_cancelled(self):
        with pytest.raises(HTTPException) as exc:
            assert_run_reviewable("CANCELLED", "approve")
        assert exc.value.status_code == 409

    def test_reject_not_allowed_from_succeeded(self):
        with pytest.raises(HTTPException) as exc:
            assert_run_reviewable("SUCCEEDED", "reject")
        assert exc.value.status_code == 409

    def test_request_rerun_not_allowed_from_succeeded(self):
        """Cannot request_rerun a already-succeeded run."""
        with pytest.raises(HTTPException) as exc:
            assert_run_reviewable("SUCCEEDED", "request_rerun")
        assert exc.value.status_code == 409

    def test_request_rerun_not_allowed_from_cancelled(self):
        with pytest.raises(HTTPException) as exc:
            assert_run_reviewable("CANCELLED", "request_rerun")
        assert exc.value.status_code == 409

    def test_unknown_action_returns_422(self):
        with pytest.raises(HTTPException) as exc:
            assert_run_reviewable("NEEDS_REVIEW", "publish")
        assert exc.value.status_code == 422

    # ── Happy paths ───────────────────────────────────────────────────────────

    def test_approve_allowed_from_needs_review(self):
        # Should not raise
        assert_run_reviewable("NEEDS_REVIEW", "approve")

    def test_reject_allowed_from_needs_review(self):
        assert_run_reviewable("NEEDS_REVIEW", "reject")

    def test_request_rerun_allowed_from_needs_review(self):
        assert_run_reviewable("NEEDS_REVIEW", "request_rerun")

    def test_request_rerun_allowed_from_failed(self):
        assert_run_reviewable("FAILED", "request_rerun")


# ─────────────────────────────────────────────────────────────────────────────
# Post-action status maps
# ─────────────────────────────────────────────────────────────────────────────


class TestPostActionStatuses:
    def test_run_becomes_succeeded_after_approve(self):
        assert RUN_STATUS_AFTER_REVIEW["approve"] == "SUCCEEDED"

    def test_run_becomes_failed_after_reject(self):
        assert RUN_STATUS_AFTER_REVIEW["reject"] == "FAILED"

    def test_run_becomes_cancelled_after_request_rerun(self):
        assert RUN_STATUS_AFTER_REVIEW["request_rerun"] == "CANCELLED"

    def test_task_becomes_completed_after_approve(self):
        assert TASK_STATUS_AFTER_REVIEW["approve"] == "COMPLETED"

    def test_task_becomes_failed_after_reject(self):
        assert TASK_STATUS_AFTER_REVIEW["reject"] == "FAILED"

    def test_task_stays_in_progress_after_request_rerun(self):
        assert TASK_STATUS_AFTER_REVIEW["request_rerun"] == "IN_PROGRESS"

    def test_draft_becomes_approved_after_approve(self):
        assert DRAFT_STATUS_AFTER_REVIEW["approve"] == "APPROVED"

    def test_draft_becomes_rejected_after_reject(self):
        assert DRAFT_STATUS_AFTER_REVIEW["reject"] == "REJECTED"

    def test_request_rerun_has_no_draft_status_change(self):
        """request_rerun leaves the existing draft untouched."""
        assert "request_rerun" not in DRAFT_STATUS_AFTER_REVIEW


# ─────────────────────────────────────────────────────────────────────────────
# Error message quality
# ─────────────────────────────────────────────────────────────────────────────


class TestErrorMessages:
    def test_409_includes_current_status(self):
        with pytest.raises(HTTPException) as exc:
            assert_run_reviewable("SUCCEEDED", "approve")
        detail = exc.value.detail
        assert "SUCCEEDED" in detail["message"]
        assert "approve" in detail["message"]

    def test_409_includes_allowed_statuses(self):
        with pytest.raises(HTTPException) as exc:
            assert_run_reviewable("QUEUED", "reject")
        detail = exc.value.detail
        assert "NEEDS_REVIEW" in detail["message"]

    def test_422_includes_action_name(self):
        with pytest.raises(HTTPException) as exc:
            assert_run_reviewable("NEEDS_REVIEW", "invalid_action")
        detail = exc.value.detail
        assert "invalid_action" in detail["message"]
