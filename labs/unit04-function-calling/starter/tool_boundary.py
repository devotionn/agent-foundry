"""Unit 04 learner starter: deterministic Function Calling boundaries."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def parse_arguments(raw: str) -> dict[str, Any]:
    """Parse a JSON object. Arrays, scalars and malformed JSON are invalid."""
    raise NotImplementedError("TODO: parse and validate a JSON object")


def execute_registered_tool(
    name: str,
    arguments: dict[str, Any],
    registry: dict[str, Callable[..., Any]],
) -> dict[str, Any]:
    """Return {'ok': True, 'result': ...} or a stable error payload."""
    raise NotImplementedError("TODO: enforce allow-list and classify tool failures")


def build_tool_message(call_id: str, name: str, payload: dict[str, Any]) -> dict[str, str]:
    """Build the tool-role message consumed by the next model round."""
    raise NotImplementedError("TODO: preserve call_id/name and JSON-encode payload")
