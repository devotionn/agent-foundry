"""Unit 11 learner starter: framework-independent graph contracts."""

from __future__ import annotations

from typing import Any


def route_after_model(state: dict[str, Any], max_rounds: int = 4) -> str:
    """Return one of: 'tools', 'end', 'error'."""
    raise NotImplementedError("TODO: route by structured state and stop runaway loops")


def append_messages(existing: list[dict], update: list[dict]) -> list[dict]:
    """Reducer: return a new list without mutating either input."""
    raise NotImplementedError("TODO: implement an immutable append reducer")


def validate_state(state: dict[str, Any]) -> None:
    """Raise ValueError when required graph-state fields have invalid types."""
    raise NotImplementedError("TODO: validate messages, round_count and error")
