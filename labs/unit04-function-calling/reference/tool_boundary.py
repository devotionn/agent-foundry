"""Maintained comparison implementation for the Unit 04 lab."""

from __future__ import annotations

import json
from collections.abc import Callable
from inspect import signature
from typing import Any


def parse_arguments(raw: str) -> dict[str, Any]:
    """Parse only JSON objects because keyword arguments require named fields."""
    try:
        value = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("tool arguments must be valid JSON") from exc
    if not isinstance(value, dict):
        raise ValueError("tool arguments must be a JSON object")
    return value


def execute_registered_tool(
    name: str,
    arguments: dict[str, Any],
    registry: dict[str, Callable[..., Any]],
) -> dict[str, Any]:
    """Execute through an allow-list and preserve recoverable failure types."""
    handler = registry.get(name)
    if handler is None:
        return {"ok": False, "error_type": "unknown_tool", "message": f"tool is not registered: {name}"}

    try:
        handler_signature = signature(handler)
    except (TypeError, ValueError):
        handler_signature = None
    if handler_signature is not None:
        try:
            handler_signature.bind(**arguments)
        except TypeError as exc:
            return {"ok": False, "error_type": "invalid_arguments", "message": str(exc)}

    try:
        return {"ok": True, "result": handler(**arguments)}
    except Exception as exc:
        return {"ok": False, "error_type": "tool_error", "message": str(exc)}


def build_tool_message(call_id: str, name: str, payload: dict[str, Any]) -> dict[str, str]:
    """Serialize the tool outcome for the model's next conversation round."""
    return {
        "role": "tool",
        "tool_call_id": call_id,
        "name": name,
        "content": json.dumps(payload, ensure_ascii=False),
    }
