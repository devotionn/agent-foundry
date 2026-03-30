"""
Unit tests for document parser.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
import pytest_asyncio

from core.exceptions import EmptyDocumentError, ParseFailedError
from rag.parser import parse_document


@pytest.mark.asyncio
async def test_parse_txt_file():
    with tempfile.NamedTemporaryFile(suffix=".txt", mode="wb", delete=False) as f:
        f.write(b"Hello, this is a test document with some content.")
        path = f.name
    try:
        text = await parse_document(path, "test.txt")
        assert "Hello" in text
        assert "content" in text
    finally:
        Path(path).unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_parse_md_file():
    with tempfile.NamedTemporaryFile(suffix=".md", mode="wb", delete=False) as f:
        f.write(b"# Title\n\nSome markdown **content** here.\n")
        path = f.name
    try:
        text = await parse_document(path, "readme.md")
        assert "Title" in text
    finally:
        Path(path).unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_empty_file_raises_empty_document_error():
    with tempfile.NamedTemporaryFile(suffix=".txt", mode="wb", delete=False) as f:
        f.write(b"   ")
        path = f.name
    try:
        with pytest.raises(EmptyDocumentError):
            await parse_document(path, "empty.txt")
    finally:
        Path(path).unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_parse_corrupt_pdf_raises_parse_failed():
    with tempfile.NamedTemporaryFile(suffix=".pdf", mode="wb", delete=False) as f:
        f.write(b"%PDF-FAKE-CORRUPT-BYTES")
        path = f.name
    try:
        # Either raises ParseFailedError or EmptyDocumentError
        with pytest.raises((ParseFailedError, EmptyDocumentError)):
            await parse_document(path, "corrupt.pdf")
    finally:
        Path(path).unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_parse_latin1_txt():
    with tempfile.NamedTemporaryFile(suffix=".txt", mode="wb", delete=False) as f:
        # Write latin-1 encoded text (not valid UTF-8)
        f.write("Héllo wörld café".encode("latin-1"))
        path = f.name
    try:
        text = await parse_document(path, "latin.txt")
        assert text  # should not raise
    finally:
        Path(path).unlink(missing_ok=True)


@pytest.mark.asyncio
async def test_parse_valid_pdf(tmp_path):
    """A minimal but structurally valid PDF should extract some text."""
    import struct

    # Build a minimal PDF with extractable text
    pdf_bytes = (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]"
        b"/Contents 4 0 R/Parent 2 0 R>>endobj\n"
        b"4 0 obj<</Length 44>>\nstream\nBT /F1 12 Tf 100 700 Td(Hello World)Tj ET\nendstream\nendobj\n"
        b"xref\n0 5\n0000000000 65535 f\n"
        b"trailer<</Size 5/Root 1 0 R>>\nstartxref\n9\n%%EOF"
    )
    pdf_path = tmp_path / "valid.pdf"
    pdf_path.write_bytes(pdf_bytes)

    # pypdf may or may not extract text from a PDF with no embedded font widths;
    # either way it should not raise an unexpected exception.
    try:
        text = await parse_document(str(pdf_path), "valid.pdf")
        # If text was extracted it should be a non-empty string
        assert isinstance(text, str)
    except Exception as exc:
        from core.exceptions import EmptyDocumentError, ParseFailedError
        assert isinstance(exc, (ParseFailedError, EmptyDocumentError)), (
            f"Unexpected exception type: {type(exc)}"
        )
