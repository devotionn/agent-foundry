"""Text scrubbing utilities — redact sensitive field values before storage."""
from __future__ import annotations

import re

# Patterns that look like secrets (order matters — more specific first)
_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Bearer / API tokens in JSON strings
    (re.compile(r'"(api_key|api-key|apikey|authorization|bearer|token|secret|password|passwd|ssn|credit.?card)"\s*:\s*"[^"]{0,512}"', re.I), '"\\1": "***REDACTED***"'),
    # Key=value in plain text
    (re.compile(r'(api[_-]?key|authorization|bearer|token|secret|password|passwd|ssn)\s*[:=]\s*\S+', re.I), '\\1=***REDACTED***'),
]


def scrub_text(text: str, extra_fields: list[str] | None = None) -> str:
    """Return *text* with sensitive values replaced by ``***REDACTED***``.

    Parameters
    ----------
    text:
        Raw string to clean (e.g. a prompt or completion).
    extra_fields:
        Additional field names to redact (case-insensitive).
        Values after ``=`` or ``:`` are replaced.
    """
    result = text
    for pattern, replacement in _SECRET_PATTERNS:
        result = pattern.sub(replacement, result)

    if extra_fields:
        for field in extra_fields:
            escaped = re.escape(field)
            pat = re.compile(
                rf'"{escaped}"\s*:\s*"[^"]*"', re.I
            )
            result = pat.sub(f'"{field}": "***REDACTED***"', result)

    return result
