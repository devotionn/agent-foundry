"""Maintained comparison implementation for the Unit 11 lab."""

from __future__ import annotations

from typing import Any


def validate_state(state: dict[str, Any]) -> None:
    """Validate the small state contract before any routing decision."""
    if not isinstance(state, dict):
        raise ValueError("state must be an object")
    required = {"messages", "tool_calls", "round_count", "error"}
    missing = sorted(required - state.keys())
    if missing:
        raise ValueError(f"state is missing required fields: {', '.join(missing)}")
    if not isinstance(state.get("messages"), list):
        raise ValueError("messages must be a list")
    if not isinstance(state["tool_calls"], list):
        raise ValueError("tool_calls must be a list")
    rounds = state.get("round_count")
    if isinstance(rounds, bool) or not isinstance(rounds, int) or rounds < 0:
        raise ValueError("round_count must be a non-negative integer")
    error = state["error"]
    if error is not None and not isinstance(error, str):
        raise ValueError("error must be a string or None")


def route_after_model(state: dict[str, Any], max_rounds: int = 4) -> str:
    """Stop on error or budget exhaustion; otherwise route by tool calls."""
    validate_state(state)
    if isinstance(max_rounds, bool) or not isinstance(max_rounds, int) or max_rounds < 1:
        raise ValueError("max_rounds must be a positive integer")
    if state["error"] is not None or state["round_count"] >= max_rounds:
        return "error"
    return "tools" if state["tool_calls"] else "end"


def append_messages(existing: list[dict], update: list[dict]) -> list[dict]:
    """Return a new list so earlier state snapshots remain trustworthy."""
    if not isinstance(existing, list) or not isinstance(update, list):
        raise ValueError("both reducer inputs must be lists")
    return [*existing, *update]
