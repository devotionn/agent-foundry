"""Telemetry helpers for LLM and connector governance records."""
from __future__ import annotations

import re
import time
from typing import Any


# ── Prompt scrubbing ──────────────────────────────────────────────────────────

# Static high-confidence patterns applied after field-based scrubbing.
# These cover common credential shapes regardless of surrounding JSON key names.
_STATIC_SCRUB_PATTERNS: list[tuple[str, str]] = [
    # HTTP Bearer tokens: "Authorization: Bearer sk-abc" or just "Bearer eyJ..."
    (r'(?i)\bBearer\s+[A-Za-z0-9._\-/+]{8,}', 'Bearer [REDACTED]'),
    # OpenAI / Anthropic / DashScope key prefixes: sk-, anth-, pat-, pk-, org-
    (r'\b(sk|anth|pat|pk|org)-[A-Za-z0-9._\-]{10,}', '[KEY_REDACTED]'),
    # AWS access key IDs (AKIA / ASIA / AROA / AIDA / AGENT prefix)
    (r'\b(AKIA|ASIA|AROA|AIDA|AGENT)[A-Z0-9]{16}\b', '[AWS_KEY_REDACTED]'),
]


def scrub_text(text: str, fields: str) -> str:
    """Redact sensitive values from *text* using two complementary strategies.

    **Strategy 1 — Field-based (configurable):**
    *fields* is a comma-separated list of field names from
    ``settings.prompt_scrub_fields``.  Two syntactic forms are redacted per name:

    * JSON key-value: ``"field_name": "any value"``  →  ``"field_name": "[REDACTED]"``
    * Env-style:      ``FIELD_NAME=value``            →  ``FIELD_NAME=[REDACTED]``

    **Strategy 2 — Static pattern-based (always applied):**
    Common credential shapes are redacted regardless of surrounding context:

    * HTTP Bearer tokens: ``Bearer <token>`` → ``Bearer [REDACTED]``
    * API key prefixes: ``sk-<key>``, ``anth-<key>``, ``pat-<key>`` …
    * AWS access key IDs: ``AKIA…`` / ``ASIA…``

    Returns the original text unchanged when *text* is empty/None.
    """
    if not text:
        return text
    # ── Strategy 1: field-based ───────────────────────────────────────────────
    for field in (f.strip() for f in (fields or "").split(",") if f.strip()):
        # JSON form: "field_name": "..."
        text = re.sub(
            rf'("{re.escape(field)}"\s*:\s*)"[^"]*"',
            r'\1"[REDACTED]"',
            text,
            flags=re.IGNORECASE,
        )
        # Env / query-string form: field_name=value (non-whitespace value)
        text = re.sub(
            rf'(?i)(?<!\w){re.escape(field)}\s*=\s*\S+',
            f'{field}=[REDACTED]',
            text,
        )
    # ── Strategy 2: static patterns ───────────────────────────────────────────
    for pattern, replacement in _STATIC_SCRUB_PATTERNS:
        text = re.sub(pattern, replacement, text)
    return text


def make_llm_record(
    *,
    node_name: str,
    model_name: str,
    prompt_version: str,
    temperature: float,
    max_tokens: int,
    prompt_tokens: int,
    completion_tokens: int,
    duration_ms: float,
    error_type: str | None = None,
    prompt_text: str | None = None,
    completion_text: str | None = None,
    storage_was_enabled: bool = False,
) -> dict[str, Any]:
    """Return a dict suitable for inserting into the llm_calls table.

    *prompt_text* and *completion_text* should already be scrubbed before
    passing to this helper.

    *storage_was_enabled* records whether ``settings.store_full_prompts`` was
    True at call time.  Persisting this per-record allows the frontend to
    distinguish three null scenarios:

    * ``storage_was_enabled=False``  → storage was off; text was never captured.
    * ``storage_was_enabled=True, error_type != null``
                                     → storage was on but the LLM call failed,
                                       so *completion_text* may be null.
    * ``storage_was_enabled=True, error_type=null, text=null``
                                     → unexpected storage error (should not
                                       occur once the code is correct).
    """
    return {
        "node_name": node_name,
        "model_name": model_name,
        "prompt_version": prompt_version,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "duration_ms": duration_ms,
        "error_type": error_type,
        "prompt_text": prompt_text,
        "completion_text": completion_text,
        "storage_was_enabled": storage_was_enabled,
    }


class LlmCallTimer:
    """Context manager that measures elapsed milliseconds."""

    def __init__(self) -> None:
        self._start: float = 0.0
        self.duration_ms: float = 0.0
        self.error_type: str | None = None

    def __enter__(self) -> "LlmCallTimer":
        self._start = time.monotonic()
        return self

    def __exit__(self, exc_type: Any, _exc_val: Any, _exc_tb: Any) -> bool:
        self.duration_ms = (time.monotonic() - self._start) * 1000
        if exc_type is not None:
            self.error_type = exc_type.__name__
        return False  # never suppress exceptions


# ── Connector governance ──────────────────────────────────────────────────────


def make_connector_record(
    *,
    connector_name: str,
    query: str,
    retry_count: int,
    duration_ms: float,
    error_type: str | None = None,
    result_count: int = 0,
) -> dict[str, Any]:
    """Return a dict describing one connector call for audit / governance logs.

    This mirrors the structure of ``tool_errors`` entries in the agent state,
    but also captures successful calls (``error_type=None``) so the full
    call history is auditable.

    Fields
    ------
    connector_name  : e.g. "web_search", "file_search"
    query           : the query string that was executed
    retry_count     : number of retries performed (0 = first attempt succeeded)
    duration_ms     : wall-clock time for the successful (or final failed) attempt
    error_type      : ``ConnectorErrorKind`` value, or ``None`` for successes
    result_count    : number of evidence candidates returned (0 for failures)
    """
    return {
        "connector_name": connector_name,
        "query": query,
        "retry_count": retry_count,
        "duration_ms": duration_ms,
        "error_type": error_type,
        "result_count": result_count,
    }


class ConnectorCallTimer:
    """Context manager that measures connector call duration in milliseconds."""

    def __init__(self) -> None:
        self._start: float = 0.0
        self.duration_ms: float = 0.0
        self.error_type: str | None = None

    def __enter__(self) -> "ConnectorCallTimer":
        self._start = time.monotonic()
        return self

    def __exit__(self, exc_type: Any, _exc_val: Any, _exc_tb: Any) -> bool:
        self.duration_ms = (time.monotonic() - self._start) * 1000
        if exc_type is not None:
            self.error_type = exc_type.__name__
        return False  # never suppress exceptions
