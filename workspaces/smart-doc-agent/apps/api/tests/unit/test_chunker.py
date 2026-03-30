"""
Unit tests for the text chunker.
"""

from __future__ import annotations

import pytest
from rag.chunker import Chunk, chunk_text


def test_empty_input_returns_empty_list():
    assert chunk_text("") == []
    assert chunk_text("   ") == []


def test_short_text_produces_one_chunk():
    text = "Hello, world! This is a short sentence."
    chunks = chunk_text(text, chunk_size=512, overlap=0)
    assert len(chunks) == 1
    assert isinstance(chunks[0], Chunk)
    assert chunks[0].chunk_index == 0


def test_chunk_indices_are_sequential():
    text = "。".join([f"这是第{i}句话" for i in range(50)]) + "。"
    chunks = chunk_text(text, chunk_size=50, overlap=10)
    for i, chunk in enumerate(chunks):
        assert chunk.chunk_index == i


def test_chunk_text_is_non_empty():
    text = "A" * 1000
    chunks = chunk_text(text, chunk_size=100, overlap=20)
    for chunk in chunks:
        assert chunk.text.strip()


def test_overlap_creates_repeated_content():
    """Adjacent chunks should share some characters when overlap > 0."""
    text = "word " * 200
    chunks = chunk_text(text, chunk_size=100, overlap=20)
    if len(chunks) > 1:
        # Last 20 chars of chunk[0] should appear somewhere near start of chunk[1]
        tail = chunks[0].text[-20:].strip()
        assert tail in chunks[1].text or len(tail) == 0  # empty if all whitespace


def test_long_single_sentence_is_split():
    long_sentence = "x" * 2000
    chunks = chunk_text(long_sentence, chunk_size=200, overlap=0)
    assert len(chunks) > 1
    for chunk in chunks:
        assert len(chunk.text) <= 200 + 1  # +1 for edge case rounding


def test_char_offset_increases_monotonically():
    text = "This is sentence one. And here is sentence two! And a third?"
    chunks = chunk_text(text, chunk_size=30, overlap=0)
    offsets = [c.char_offset for c in chunks]
    assert offsets == sorted(offsets)
