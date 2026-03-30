"""
Security utilities for file upload validation and input sanitisation.
All checks prefer explicit allowlisting over denylist patterns.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from fastapi import UploadFile

from core.config import settings
from core.exceptions import (
    FileTooLargeError,
    FileTypeNotAllowedError,
    QueryTooLongError,
)

# ── File upload ────────────────────────────────────────────────────────────────

# Mapping: lowercase extension → (display name, allowed MIME types, magic bytes)
_ALLOWED_EXTENSIONS: dict[str, tuple[str, set[str], list[bytes]]] = {
    ".pdf": (
        "PDF",
        {"application/pdf", "application/x-pdf"},
        [b"%PDF-"],                  # magic bytes prefix
    ),
    ".txt": (
        "Plain Text",
        {"text/plain"},
        [],                          # no reliable magic bytes for plain text
    ),
    ".md": (
        "Markdown",
        {"text/markdown", "text/plain", "text/x-markdown"},
        [],
    ),
}

_MAX_MAGIC_READ = 8  # bytes; enough to check %PDF-


async def validate_upload_file(file: UploadFile) -> bytes:
    """
    Read and validate an uploaded file.

    Returns the raw file bytes if valid.
    Raises FileTooLargeError / FileTypeNotAllowedError on violation.
    """
    # — Extension check ————————————————————————————————————————————————————————
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in _ALLOWED_EXTENSIONS:
        raise FileTypeNotAllowedError(
            f"Extension '{suffix}' is not allowed. "
            f"Supported: {', '.join(_ALLOWED_EXTENSIONS)}"
        )

    # — Read contents ──────────────────────────────────────────────────────────
    content = await file.read()

    # — Size check ─────────────────────────────────────────────────────────────
    if len(content) > settings.MAX_UPLOAD_SIZE_BYTES:
        mb = settings.MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)
        raise FileTooLargeError(f"File exceeds {mb} MB limit.")

    # — Magic bytes check for PDF ──────────────────────────────────────────────
    _, allowed_mimes, magic_list = _ALLOWED_EXTENSIONS[suffix]
    for magic in magic_list:
        if not content[: len(magic)].startswith(magic):
            raise FileTypeNotAllowedError(
                f"File content does not match declared extension '{suffix}'."
            )

    return content


def safe_filename(original: str) -> str:
    """
    Convert an arbitrary filename to a filesystem-safe string.

    - Normalises Unicode to NFC
    - Keeps alphanumerics, hyphens, underscores, dots
    - Replaces everything else with '_'
    - Truncates stem to 200 chars
    """
    # Normalise unicode
    name = unicodedata.normalize("NFC", original)
    stem = Path(name).stem
    suffix = Path(name).suffix.lower()

    # Allow a-z, A-Z, 0-9, -, _, .
    safe_stem = re.sub(r"[^\w\-]", "_", stem)[:200]
    if not safe_stem:
        safe_stem = "document"
    return f"{safe_stem}{suffix}"


# ── Query sanitisation ─────────────────────────────────────────────────────────

# Patterns that could indicate prompt injection attempts (for logging/telemetry)
_INJECTION_PATTERNS = re.compile(
    r"(ignore (previous|all|above)|you are now|forget (your|all)|"
    r"system:\s|<\|im_start\||<\|im_end\||assistant:\s|user:\s)",
    re.IGNORECASE,
)


def sanitize_query(text: str) -> str:
    """
    Clean a user query before passing it to the LLM.

    - Strips null bytes and non-printable control characters
    - Normalises whitespace
    - Enforces maximum length from settings
    - Does NOT strip the query for injection patterns — logs a warning instead
      (the model's system prompt enforces the boundary)
    """
    if not text:
        return ""

    # Remove null bytes and C0/C1 control chars (except newlines/tabs)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", text)

    # Normalise whitespace runs (keep single spaces / single newlines)
    text = re.sub(r"[ \t\r]+", " ", text).strip()

    # Log potential injection attempts (don't block — false positives are bad UX)
    if _INJECTION_PATTERNS.search(text):
        import structlog
        structlog.get_logger(__name__).warning(
            "potential_prompt_injection_detected",
            query_preview=text[:120],
        )

    # Enforce length limit
    if len(text) > settings.MAX_QUERY_LENGTH:
        raise QueryTooLongError(
            f"Query must be ≤ {settings.MAX_QUERY_LENGTH} characters "
            f"(got {len(text)})."
        )

    return text
