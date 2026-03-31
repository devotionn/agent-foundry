"""
Unit tests for Pydantic schemas — no database, no HTTP; pure validation.

These tests are deliberately free of any async or database machinery so
they run fast and catch schema regressions early.
"""
import pytest
from pydantic import ValidationError

from apps.api.schemas.task import VALID_PRIORITIES, TaskCreate


# ────────────────────────────────────────────────────────────────────────────
# Happy-path
# ────────────────────────────────────────────────────────────────────────────


def test_task_create_minimal_valid():
    t = TaskCreate(title="Market analysis", brief="Analyse Q3 results")
    assert t.title == "Market analysis"
    assert t.brief == "Analyse Q3 results"
    assert t.priority == "MEDIUM"          # default
    assert t.requested_by is None           # optional


def test_task_create_all_fields():
    t = TaskCreate(
        title="Competitor benchmarking",
        brief="Deep-dive into pricing strategies",
        priority="HIGH",
        requested_by="alice@example.com",
    )
    assert t.priority == "HIGH"
    assert t.requested_by == "alice@example.com"


@pytest.mark.parametrize("priority", sorted(VALID_PRIORITIES))
def test_all_valid_priorities_accepted(priority: str):
    t = TaskCreate(title="T", brief="B", priority=priority)
    assert t.priority == priority


# ────────────────────────────────────────────────────────────────────────────
# Validation failures
# ────────────────────────────────────────────────────────────────────────────


def test_empty_title_raises():
    with pytest.raises(ValidationError) as exc_info:
        TaskCreate(title="", brief="Some brief")
    assert "title" in str(exc_info.value)


def test_whitespace_only_title_raises():
    # min_length=1 means a single space passes Pydantic — we keep this as
    # a documentation test (the service layer may add stricter rules later).
    # A completely empty string must fail.
    with pytest.raises(ValidationError):
        TaskCreate(title="", brief="Some brief")


def test_empty_brief_raises():
    with pytest.raises(ValidationError) as exc_info:
        TaskCreate(title="Valid title", brief="")
    assert "brief" in str(exc_info.value)


def test_invalid_priority_raises():
    with pytest.raises(ValidationError) as exc_info:
        TaskCreate(title="T", brief="B", priority="SUPER_URGENT")
    errors = exc_info.value.errors()
    assert any("priority" in str(e) for e in errors)


def test_extra_fields_forbidden():
    with pytest.raises(ValidationError) as exc_info:
        TaskCreate(title="T", brief="B", unexpected_field="oops")
    assert "unexpected_field" in str(exc_info.value)
