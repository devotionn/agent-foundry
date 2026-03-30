"""
Unit tests for input sanitisation (core.security).
"""

from __future__ import annotations

import pytest
from core.exceptions import QueryTooLongError
from core.security import safe_filename, sanitize_query


# ── sanitize_query ─────────────────────────────────────────────────────────────

def test_sanitize_query_strips_null_bytes():
    result = sanitize_query("hello\x00world")
    assert "\x00" not in result
    assert "hello" in result


def test_sanitize_query_strips_control_chars():
    result = sanitize_query("test\x01\x02\x08text")
    assert result == "testtext"


def test_sanitize_query_normalises_whitespace():
    result = sanitize_query("  too   many   spaces  ")
    assert result == "too many spaces"


def test_sanitize_query_raises_on_too_long():
    from core.config import settings
    long_text = "x" * (settings.MAX_QUERY_LENGTH + 1)
    with pytest.raises(QueryTooLongError):
        sanitize_query(long_text)


def test_sanitize_query_empty_string():
    assert sanitize_query("") == ""


# ── safe_filename ──────────────────────────────────────────────────────────────

def test_safe_filename_strips_path_traversal():
    result = safe_filename("../../etc/passwd")
    assert ".." not in result
    assert "/" not in result


def test_safe_filename_keeps_extension():
    result = safe_filename("my document.pdf")
    assert result.endswith(".pdf")


def test_safe_filename_replaces_spaces():
    result = safe_filename("my file name.txt")
    assert " " not in result


def test_safe_filename_handles_empty_stem():
    # ".txt" is treated by pathlib as a stem with no extension on some Python versions;
    # safe_filename should always return a non-empty string without raising.
    result = safe_filename(".txt")
    assert len(result) > 0
    assert "/" not in result
    assert ".." not in result


def test_safe_filename_handles_unicode():
    result = safe_filename("文档.pdf")
    assert result.endswith(".pdf")
    assert len(result) > 4
