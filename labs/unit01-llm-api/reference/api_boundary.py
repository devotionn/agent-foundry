"""Maintained comparison implementation for the Unit 01 lab.

Read this only after recording an independent attempt in ``learning-log.md``.
"""

from __future__ import annotations

from typing import Any


def _required_text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def build_messages(system_prompt: str, user_prompt: str) -> list[dict[str, str]]:
    """Build the two-message contract without changing learner input."""
    _required_text(system_prompt, "system_prompt")
    _required_text(user_prompt, "user_prompt")
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def extract_text(response: dict[str, Any]) -> str:
    """Return trimmed assistant text or raise a boundary-level error."""
    try:
        content = response["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("response has no assistant content") from exc
    if not isinstance(content, str) or not content.strip():
        raise ValueError("response has no assistant content")
    return content.strip()


def extract_usage(response: dict[str, Any]) -> dict[str, int] | None:
    """Normalize token counts while allowing usage-less streaming chunks."""
    usage = response.get("usage")
    if usage is None:
        return None
    if not isinstance(usage, dict):
        raise ValueError("usage must be an object")

    fields = ("prompt_tokens", "completion_tokens", "total_tokens")
    normalized: dict[str, int] = {}
    for field in fields:
        value = usage.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"usage.{field} must be a non-negative integer")
        normalized[field] = value
    return normalized
