"""
Sliding-window text chunker.

Splits a document into overlapping chunks that fit within a token-like
character budget.  Works with both Latin and CJK (Chinese/Japanese/Korean)
text by splitting on sentence boundaries first, then falling back to
character-level windows.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from core.config import settings


@dataclass(slots=True)
class Chunk:
    """A single chunk of text from a document."""
    text: str
    chunk_index: int
    char_offset: int   # offset of first char in original document text


# Sentence-ending punctuation for both Latin and CJK
_SENTENCE_END = re.compile(r"(?<=[。！？.!?\n])\s*")


def chunk_text(
    text: str,
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> list[Chunk]:
    """
    Split *text* into overlapping chunks.

    Args:
        text:       Full document text.
        chunk_size: Target max chars per chunk (defaults to settings value).
        overlap:    Overlap chars between consecutive chunks.

    Returns:
        List of Chunk objects in document order.
    """
    chunk_size = chunk_size or settings.CHUNK_SIZE
    overlap = overlap if overlap is not None else settings.CHUNK_OVERLAP

    if not text.strip():
        return []

    sentences = _split_sentences(text)
    chunks: list[Chunk] = []
    current_parts: list[str] = []
    current_len = 0
    char_offset = 0
    chunk_start_offset = 0

    for sent in sentences:
        sent_len = len(sent)

        # If a single sentence exceeds chunk_size, split it hard
        if sent_len > chunk_size:
            # Flush current buffer first
            if current_parts:
                chunk_text_str = "".join(current_parts).strip()
                if chunk_text_str:
                    chunks.append(
                        Chunk(
                            text=chunk_text_str,
                            chunk_index=len(chunks),
                            char_offset=chunk_start_offset,
                        )
                    )
            # Hard-split the long sentence
            for sub_chunk in _hard_split(sent, chunk_size, overlap):
                chunks.append(
                    Chunk(
                        text=sub_chunk,
                        chunk_index=len(chunks),
                        char_offset=char_offset,
                    )
                )
                char_offset += len(sub_chunk) - overlap
            current_parts = []
            current_len = 0
            chunk_start_offset = char_offset
            char_offset += sent_len
            continue

        # Would adding this sentence exceed the budget?
        if current_len + sent_len > chunk_size and current_parts:
            chunk_text_str = "".join(current_parts).strip()
            if chunk_text_str:
                chunks.append(
                    Chunk(
                        text=chunk_text_str,
                        chunk_index=len(chunks),
                        char_offset=chunk_start_offset,
                    )
                )
            # Overlap: keep the tail of the current buffer as prefix
            overlap_text = _tail_chars("".join(current_parts), overlap)
            current_parts = [overlap_text] if overlap_text else []
            current_len = len(overlap_text)
            chunk_start_offset = char_offset - current_len

        current_parts.append(sent)
        current_len += sent_len
        char_offset += sent_len

    # Flush remainder
    if current_parts:
        chunk_text_str = "".join(current_parts).strip()
        if chunk_text_str:
            chunks.append(
                Chunk(
                    text=chunk_text_str,
                    chunk_index=len(chunks),
                    char_offset=chunk_start_offset,
                )
            )

    return chunks


# ── helpers ────────────────────────────────────────────────────────────────────

def _split_sentences(text: str) -> list[str]:
    """Split text on sentence-ending punctuation; preserve the delimiter."""
    parts = _SENTENCE_END.split(text)
    # Filter blank parts but keep non-trivial whitespace
    return [p for p in parts if p]


def _tail_chars(text: str, n: int) -> str:
    """Return the last *n* characters of *text*."""
    return text[-n:] if n > 0 else ""


def _hard_split(text: str, size: int, overlap: int) -> list[str]:
    """Split a long string into character windows of *size* with *overlap*."""
    step = max(size - overlap, 1)
    return [text[i: i + size] for i in range(0, len(text), step) if text[i: i + size].strip()]
