"""Maintained comparison implementation for the Unit 14 lab."""

from __future__ import annotations

from typing import Any


def keyword_coverage(answer: str, expected_keywords: list[str]) -> float:
    """Measure unique, non-blank rubric terms with case-insensitive matching."""
    if not isinstance(answer, str) or not isinstance(expected_keywords, list):
        raise ValueError("answer must be text and expected_keywords must be a list")
    normalized = {
        keyword.strip().casefold()
        for keyword in expected_keywords
        if isinstance(keyword, str) and keyword.strip()
    }
    if not normalized:
        return 0.0
    folded_answer = answer.casefold()
    matched = sum(keyword in folded_answer for keyword in normalized)
    return matched / len(normalized)


def route_accuracy(records: list[dict[str, Any]]) -> float:
    """Compute exact-match accuracy and reject incomplete evidence."""
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    if not records:
        return 0.0
    correct = 0
    for record in records:
        if not isinstance(record, dict) or "expected_route" not in record or "actual_route" not in record:
            raise ValueError("each record requires expected_route and actual_route")
        correct += record["expected_route"] == record["actual_route"]
    return correct / len(records)


def classify_failure(record: dict[str, Any]) -> str:
    """Return the earliest failed stage so downstream symptoms do not hide cause."""
    fields = (
        ("route_ok", "routing"),
        ("retrieval_ok", "retrieval"),
        ("answer_ok", "generation"),
        ("citations_ok", "citation"),
    )
    if not isinstance(record, dict) or any(type(record.get(field)) is not bool for field, _ in fields):
        raise ValueError("all pipeline evidence fields must be booleans")
    for field, failure in fields:
        if not record[field]:
            return failure
    return "none"
