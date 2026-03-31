"""
Input sanitizer — applied at pipeline boundary to all user-provided text.

Design principles:
- Truncate long inputs that could exhaust token budgets
- Strip null bytes that corrupt logging / storage
- Flag common prompt-injection patterns (log warning, don't block)
- Never raise — returns best-effort cleaned text
"""
from __future__ import annotations

import re

# ── Constants ─────────────────────────────────────────────────────────────────

MAX_INPUT_CHARS = 10_000
"""Hard limit per input field before truncation."""

# Patterns that suggest prompt injection attempts.
# We log + flag these; we do NOT silently drop them — the audit trail
# and structured-output requirement in downstream nodes provide the real defence.
_INJECTION_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("script_tag",             re.compile(r"<\s*script", re.I | re.S)),
    ("ignore_instructions",    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions?", re.I)),
    ("system_role_injection",  re.compile(r"^\s*system\s*:", re.I | re.M)),
    ("template_injection",     re.compile(r"\{\{.{0,200}?\}\}", re.S)),
    ("jailbreak_dan",          re.compile(r"\bDAN\b|\bjailbreak\b", re.I)),
    ("prompt_boundary",        re.compile(r"---+\s*(?:SYSTEM|INSTRUCTION|PROMPT)\s*---+", re.I)),
]


# ── Public API ────────────────────────────────────────────────────────────────

def sanitize_input(text: str) -> tuple[str, list[str]]:
    """Clean user input before it enters the agent pipeline.

    Args:
        text: Raw user-provided text (subject, body, etc.)

    Returns:
        (cleaned_text, warnings) where warnings is a list of string flags.
        Never raises; returns ("", []) for None/empty input.
    """
    if not text:
        return "", []

    warnings: list[str] = []

    # 1. Truncate
    if len(text) > MAX_INPUT_CHARS:
        text = text[:MAX_INPUT_CHARS]
        warnings.append("INPUT_TRUNCATED")

    # 2. Strip null bytes (corrupt logging, DB storage)
    cleaned = text.replace("\x00", "")
    if len(cleaned) < len(text):
        warnings.append("NULL_BYTES_REMOVED")

    # 3. Flag injection patterns (detection only — don't remove)
    for flag_name, pat in _INJECTION_PATTERNS:
        if pat.search(cleaned):
            warnings.append(f"POSSIBLE_INJECTION:{flag_name}")
            break  # one warning is enough

    return cleaned, warnings


def sanitize_fields(**fields: str) -> tuple[dict[str, str], list[str]]:
    """Sanitize multiple named fields at once.

    Returns:
        (cleaned_dict, combined_warnings)
    """
    result: dict[str, str] = {}
    all_warnings: list[str] = []
    for name, value in fields.items():
        cleaned, warnings = sanitize_input(value or "")
        result[name] = cleaned
        for w in warnings:
            all_warnings.append(f"{name}:{w}")
    return result, all_warnings


# ── Storage sanitizer (PII masking before DB write) ──────────────────────────

# Patterns to redact from prompt text before storing in DB.
# These replace matches with a [REDACTED-<TYPE>] placeholder.
_PII_PATTERNS: list[tuple[str, re.Pattern, str]] = [
    ("SSN",         re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),                        "[REDACTED-SSN]"),
    ("CARD",        re.compile(r"\b(?:\d[ -]?){13,16}\b"),                       "[REDACTED-CARD]"),
    ("EMAIL",       re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED-EMAIL]"),
    ("PASSWORD",    re.compile(r"\b(?:password|passwd|pwd)\s*[:=]\s*\S+", re.I), "[REDACTED-PASSWORD]"),
]

MAX_STORED_PROMPT_CHARS = 16_000
"""Hard cap for stored prompt text to avoid bloating the DB."""


def sanitize_for_storage(text: str) -> str:
    """Mask PII before storing prompt text in the database.

    Applies regex-based redaction for common PII types.
    Truncates to MAX_STORED_PROMPT_CHARS.
    Never raises — returns best-effort result.
    """
    if not text:
        return ""
    for _label, pattern, replacement in _PII_PATTERNS:
        text = pattern.sub(replacement, text)
    return text[:MAX_STORED_PROMPT_CHARS]
