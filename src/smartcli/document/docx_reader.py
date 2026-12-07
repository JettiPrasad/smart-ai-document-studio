"""Microsoft Word (.docx) document reader preserving headings, paragraphs, and tables."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.opc.exceptions import PackageNotFoundError

from smartcli.models.schemas import DocumentContent, DocumentPage
from smartcli.utils.errors import DocumentError


def _heading_prefix(style_name: str | None) -> str:
    if not style_name:
        return ""
    lower = style_name.lower()
    if lower.startswith("heading"):
        parts = lower.split()
        if len(parts) >= 2 and parts[1].isdigit():
            level = min(int(parts[1]), 6)
            return "#" * level + " "
        return "## "
    if lower == "title":
        return "# "
    return ""


def read_docx(file_path: Path) -> DocumentContent:
    """Extract structured text from a .docx file."""
    try:
        doc = Document(str(file_path))
    except (PackageNotFoundError, ValueError, KeyError, OSError) as exc:
        raise DocumentError(
            f"Unable to read DOCX '{file_path.name}': {exc}",
            hint="Ensure the file is a valid, unencrypted .docx document.",
        ) from exc

    blocks: list[str] = []
    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = para.style.name if para.style else None
        prefix = _heading_prefix(style_name)
        blocks.append(f"{prefix}{text}")

    for table_idx, table in enumerate(doc.tables, start=1):
        rows_text: list[str] = []
        for row in table.rows:
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
            if any(cells):
                rows_text.append(" | ".join(cells))
        if rows_text:
            blocks.append(f"[Table {table_idx}]\n" + "\n".join(rows_text))

    full_text = "\n\n".join(blocks).strip()
    if not full_text:
        raise DocumentError(f"DOCX '{file_path.name}' is empty or contains no readable text.")

    pages = [DocumentPage(page_number=1, text=full_text)]
    return DocumentContent(
        source_name=file_path.name,
        file_type="docx",
        text=full_text,
        pages=pages,
        page_count=1,
        word_count=len(full_text.split()),
        char_count=len(full_text),
        metadata={"paragraphs": len(doc.paragraphs), "tables": len(doc.tables)},
    )
