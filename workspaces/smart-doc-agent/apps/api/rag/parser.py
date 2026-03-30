"""
Document text extraction for PDF, plain text, and Markdown files.
"""

from __future__ import annotations

from pathlib import Path

from core.exceptions import EmptyDocumentError, ParseFailedError


async def parse_document(file_path: str | Path, filename: str) -> str:
    """
    Extract raw text from a document file.

    Args:
        file_path: Absolute or relative path to the saved file.
        filename:  Original filename (used to determine format).

    Returns:
        Extracted text as a single string.

    Raises:
        ParseFailedError: If the file cannot be parsed.
        EmptyDocumentError: If the extracted text is empty or whitespace-only.
    """
    path = Path(file_path)
    suffix = Path(filename).suffix.lower()

    try:
        if suffix == ".pdf":
            text = _parse_pdf(path)
        else:
            # .txt and .md: read as UTF-8, fall back to latin-1
            text = _read_text(path)
    except (ParseFailedError, EmptyDocumentError):
        raise
    except Exception as exc:
        raise ParseFailedError(
            f"Failed to parse '{filename}': {exc}"
        ) from exc

    stripped = text.strip()
    if not stripped:
        raise EmptyDocumentError(f"'{filename}' contains no extractable text.")

    return stripped


def _parse_pdf(path: Path) -> str:
    """Extract text from a PDF using pypdf."""
    try:
        import pypdf  # lazy import: not needed for TXT/MD paths
    except ImportError as exc:
        raise ParseFailedError("pypdf is not installed.") from exc

    try:
        reader = pypdf.PdfReader(str(path))
    except Exception as exc:
        raise ParseFailedError(f"Cannot open PDF: {exc}") from exc

    pages: list[str] = []
    for page_num, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
            pages.append(text)
        except Exception:
            # Skip un-parseable pages rather than failing the whole document
            pages.append(f"[Page {page_num}: extraction failed]")

    return "\n\n".join(pages)


def _read_text(path: Path) -> str:
    """Read a text/markdown file, trying UTF-8 then latin-1."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="latin-1")
