"""Unified document loader dispatching by file extension."""

from __future__ import annotations

from pathlib import Path

from smartcli.document.docx_reader import read_docx
from smartcli.document.pdf_reader import read_pdf
from smartcli.document.text_reader import read_csv_file, read_text_file
from smartcli.models.schemas import DocumentContent, DocumentPage
from smartcli.utils.errors import DocumentError
from smartcli.utils.validators import validate_input_file


def load_document(file_path: str | Path) -> DocumentContent:
    """Validate and extract normalized content from a supported document file."""
    resolved = validate_input_file(file_path)
    ext = resolved.suffix.lower()

    if ext == ".pdf":
        return read_pdf(resolved)
    if ext == ".docx":
        return read_docx(resolved)
    if ext in {".txt", ".md"}:
        return read_text_file(resolved)
    if ext == ".csv":
        return read_csv_file(resolved)

    raise DocumentError(f"Unsupported file extension: '{ext}'.")


def load_raw_text(text: str, source_name: str = "inline_text") -> DocumentContent:
    """Wrap raw user-provided text into a normalized DocumentContent object."""
    cleaned = text.strip()
    if not cleaned:
        raise DocumentError("Input text is empty. Provide non-empty text to process.")

    return DocumentContent(
        source_name=source_name,
        file_type="text",
        text=cleaned,
        pages=[DocumentPage(page_number=1, text=cleaned)],
        page_count=1,
        word_count=len(cleaned.split()),
        char_count=len(cleaned),
        metadata={"inline": True},
    )
