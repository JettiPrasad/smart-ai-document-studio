"""Plain text, Markdown, and CSV document readers."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from smartcli.models.schemas import DocumentContent, DocumentPage
from smartcli.utils.errors import DocumentError

FALLBACK_ENCODINGS = ("utf-8", "utf-8-sig", "cp1252", "latin-1")


def _read_text_with_fallback(file_path: Path) -> tuple[str, str]:
    raw_bytes = file_path.read_bytes()
    if not raw_bytes.strip():
        raise DocumentError(f"File '{file_path.name}' is empty.")

    for enc in FALLBACK_ENCODINGS:
        try:
            return raw_bytes.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise DocumentError(
        f"Unable to decode '{file_path.name}' using supported text encodings.",
        hint="Convert the file to UTF-8 and try again.",
    )


def _split_markdown_sections(text: str) -> list[DocumentPage]:
    """Split markdown into logical sections by top-level headings for better location tracking."""
    lines = text.splitlines()
    sections: list[DocumentPage] = []
    current_title: str | None = None
    current_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("# ") or stripped.startswith("## "):
            if current_lines and "\n".join(current_lines).strip():
                sections.append(
                    DocumentPage(
                        page_number=len(sections) + 1,
                        text="\n".join(current_lines).strip(),
                        section_title=current_title,
                    )
                )
            current_title = stripped.lstrip("#").strip()
            current_lines = [line]
        else:
            current_lines.append(line)

    if current_lines and "\n".join(current_lines).strip():
        sections.append(
            DocumentPage(
                page_number=len(sections) + 1,
                text="\n".join(current_lines).strip(),
                section_title=current_title,
            )
        )

    return sections or [DocumentPage(page_number=1, text=text.strip())]


def read_text_file(file_path: Path) -> DocumentContent:
    """Read .txt or .md files into DocumentContent."""
    try:
        text, encoding_used = _read_text_with_fallback(file_path)
    except OSError as exc:
        raise DocumentError(f"Failed to read '{file_path.name}': {exc}") from exc

    cleaned = text.strip()
    if not cleaned:
        raise DocumentError(f"File '{file_path.name}' is empty.")

    ext = file_path.suffix.lower().lstrip(".")
    pages = (
        _split_markdown_sections(cleaned)
        if ext == "md"
        else [DocumentPage(page_number=1, text=cleaned)]
    )

    return DocumentContent(
        source_name=file_path.name,
        file_type=ext,
        text=cleaned,
        pages=pages,
        page_count=len(pages),
        word_count=len(cleaned.split()),
        char_count=len(cleaned),
        metadata={"encoding": encoding_used},
    )


def read_csv_file(file_path: Path) -> DocumentContent:
    """Read a .csv file and normalize it into structured readable rows."""
    try:
        raw_text, encoding_used = _read_text_with_fallback(file_path)
    except OSError as exc:
        raise DocumentError(f"Failed to read CSV '{file_path.name}': {exc}") from exc

    try:
        reader = csv.reader(io.StringIO(raw_text))
        rows = [row for row in reader if any(cell.strip() for cell in row)]
    except csv.Error as exc:
        raise DocumentError(f"Malformed CSV in '{file_path.name}': {exc}") from exc

    if not rows:
        raise DocumentError(f"CSV file '{file_path.name}' contains no data rows.")

    headers = rows[0]
    data_rows = rows[1:]

    formatted_lines = ["Columns: " + " | ".join(h.strip() for h in headers)]
    formatted_lines.append("-" * min(80, max(20, len(formatted_lines[0]))))
    for idx, row in enumerate(data_rows, start=1):
        pairs = []
        for col_idx, value in enumerate(row):
            col_name = headers[col_idx].strip() if col_idx < len(headers) else f"col_{col_idx + 1}"
            pairs.append(f"{col_name}={value.strip()}")
        formatted_lines.append(f"Row {idx}: " + "; ".join(pairs))

    full_text = "\n".join(formatted_lines)
    return DocumentContent(
        source_name=file_path.name,
        file_type="csv",
        text=full_text,
        pages=[DocumentPage(page_number=1, text=full_text, section_title="CSV Table")],
        page_count=1,
        word_count=len(full_text.split()),
        char_count=len(full_text),
        metadata={
            "encoding": encoding_used,
            "columns": headers,
            "row_count": len(data_rows),
        },
    )
