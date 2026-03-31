"""
LLM client — thin wrapper around DashScope's OpenAI-compatible Chat API.

Responsibilities:
  - All settings come from config.get_settings() (no direct os.getenv).
  - Returns (parsed_json | None, LLMCallMeta) so callers can handle both
    success and fallback paths uniformly.
  - Records model, prompt_tokens, completion_tokens, duration_ms, error
    in the returned LLMCallMeta dataclass.
  - Never raises — always returns a result object even on failure.

Usage::

    result, meta = await llm_call(
        system=CLASSIFY_SYSTEM,
        user=CLASSIFY_USER.format(subject=..., body=...),
        tag="classify",
    )
    if result is not None:
        category = result["category"]
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)

# JSON extraction: handle responses like ```json\n{...}\n```
import re
_JSON_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S)
_JSON_BARE   = re.compile(r"(\{.*\})", re.S)


def _extract_json(text: str) -> dict | None:
    """Try to extract the first valid JSON object from a model response."""
    for pattern in (_JSON_FENCE, _JSON_BARE):
        m = pattern.search(text)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                continue
    return None


@dataclass
class LLMCallMeta:
    """Telemetry produced by a single LLM call — written into StepLog."""
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    duration_ms: int = 0
    temperature: float = 0.1
    max_tokens: int = 512
    error: str | None = None
    # Structured error classification — one of:
    # "api_key" | "http" | "json_parse" | "schema_violation" | "exception" | "settings"
    error_type: str | None = None
    prompt_version: str = ""


async def llm_call(
    system: str,
    user: str,
    tag: str = "llm",
    prompt_version: str = "",
    max_tokens: int = 512,
    temperature: float = 0.1,
    parse_json: bool = True,
) -> tuple[dict[str, Any] | None, LLMCallMeta]:
    """Call DashScope and return (parsed_json | None, meta).

    When parse_json=False, returns ({"content": raw_text}, meta) on success
    so callers can access prose completions without JSON extraction.

    Returns (None, meta_with_error) if:
    - API key is absent or starts with 'test' (test environment).
    - The HTTP call fails.
    - The response cannot be parsed as JSON (when parse_json=True).
    """
    meta = LLMCallMeta(
        prompt_version=prompt_version,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    start = time.monotonic()

    # --- Settings -----------------------------------------------------------
    # All config comes from settings, never os.getenv.
    try:
        from config import get_settings
        settings = get_settings()
        api_key  = settings.dashscope_api_key
        model    = settings.llm_model
        base_url = settings.dashscope_base_url
    except Exception as exc:
        meta.error = f"settings_error: {exc}"
        meta.error_type = "settings"
        meta.duration_ms = int((time.monotonic() - start) * 1000)
        return None, meta

    meta.model = model

    # --- Test / missing key guard -------------------------------------------
    if not api_key or api_key.startswith("test"):
        meta.error = "api_key_absent_or_test"
        meta.error_type = "api_key"
        meta.duration_ms = int((time.monotonic() - start) * 1000)
        return None, meta

    # --- HTTP call ----------------------------------------------------------
    try:
        import httpx

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user",   "content": user},
                    ],
                    "max_tokens":  max_tokens,
                    "temperature": temperature,
                },
            )

        meta.duration_ms = int((time.monotonic() - start) * 1000)

        if resp.status_code != 200:
            meta.error = f"http_{resp.status_code}: {resp.text[:200]}"
            meta.error_type = "http"
            log.warning("llm_call[%s] HTTP %s: %s", tag, resp.status_code, resp.text[:200])
            return None, meta

        data = resp.json()
        usage = data.get("usage") or {}
        meta.prompt_tokens     = usage.get("prompt_tokens",     0)
        meta.completion_tokens = usage.get("completion_tokens", 0)

        raw_text = data["choices"][0]["message"]["content"]

        if not parse_json:
            content = raw_text.strip()
            if not content:
                meta.error = "empty_response"
                meta.error_type = "json_parse"
                return None, meta
            return {"content": content}, meta

        parsed = _extract_json(raw_text)
        if parsed is None:
            meta.error = f"json_parse_failed: {raw_text[:200]}"
            meta.error_type = "json_parse"
            log.warning("llm_call[%s] could not parse JSON from: %s", tag, raw_text[:200])
            return None, meta

        return parsed, meta

    except Exception as exc:
        meta.duration_ms = int((time.monotonic() - start) * 1000)
        meta.error = f"exception: {exc}"
        meta.error_type = "exception"
        log.warning("llm_call[%s] failed: %s", tag, exc)
        return None, meta
