"""Unit 01 learner starter.  Pure functions only; no network calls on import."""

from __future__ import annotations

from typing import Any


def build_messages(system_prompt: str, user_prompt: str) -> list[dict[str, str]]:
    """Return exactly one system message followed by one user message."""
    raise NotImplementedError("TODO: validate non-empty prompts and build messages")


def extract_text(response: dict[str, Any]) -> str:
    """Extract the first assistant text; reject a missing or empty answer."""
    raise NotImplementedError("TODO: handle missing choices/message/content safely")


def extract_usage(response: dict[str, Any]) -> dict[str, int] | None:
    """Return normalized token usage, or None when a streaming response omits it."""
    raise NotImplementedError("TODO: normalize prompt/completion/total token fields")
