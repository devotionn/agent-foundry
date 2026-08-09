"""Unit 14 learner starter: deterministic metrics with explicit limitations."""

from __future__ import annotations

from typing import Any


def keyword_coverage(answer: str, expected_keywords: list[str]) -> float:
    """Return case-insensitive matched-keyword ratio in [0, 1]."""
    raise NotImplementedError("TODO: define empty-keyword and normalization behavior")


def route_accuracy(records: list[dict[str, Any]]) -> float:
    """Each record has expected_route and actual_route; empty input returns 0."""
    raise NotImplementedError("TODO: compute exact-match route accuracy")


def classify_failure(record: dict[str, Any]) -> str:
    """Return retrieval, generation, citation, routing or none."""
    raise NotImplementedError("TODO: classify by explicit boolean evidence fields")
