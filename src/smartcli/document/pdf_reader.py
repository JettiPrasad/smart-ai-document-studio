"""PDF document reader with scanned-PDF and encryption detection."""

from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from smartcli.models.schemas import DocumentContent, DocumentPage
from smartcli.utils.errors import DocumentError, ScannedPDFError


def read_pdf(file_path: Path) -> DocumentContent:
    """Extract text and page metadata from a PDF file."""
    try:
        reader = PdfReader(str(file_path))
    except PdfReadError as exc:
        raise DocumentError(
            f"Unable to read PDF '{file_path.name}': {exc}",
            hint="The file may be corrupted or not a valid PDF.",
        ) from exc
    except OSError as exc:
        raise DocumentError(f"Failed to open PDF '{file_path.name}': {exc}") from exc

    if reader.is_encrypted:
        try:
            decrypt_result = reader.decrypt("")
            if decrypt_result == 0:
                raise DocumentError(
                    f"PDF '{file_path.name}' is password-protected/encrypted.",
                    hint="Decrypt the PDF before processing it with SmartCLI.",
                )
        except DocumentError:
            raise
        except Exception as exc:
            raise DocumentError(
                f"PDF '{file_path.name}' is encrypted and cannot be read without a password."
            ) from exc

    total_pages = len(reader.pages)
    if total_pages == 0:
        raise DocumentError(f"PDF '{file_path.name}' contains 0 pages.")

    pages: list[DocumentPage] = []
    non_empty_chars = 0

    for idx, page in enumerate(reader.pages, start=1):
        try:
            raw_text = page.extract_text() or ""
        except Exception as exc:
            raise DocumentError(
                f"Error extracting text from page {idx} of '{file_path.name}': {exc}"
            ) from exc

        cleaned = "\n".join(line.rstrip() for line in raw_text.splitlines()).strip()
        non_empty_chars += len("".join(cleaned.split()))
        pages.append(DocumentPage(page_number=idx, text=cleaned))

    if non_empty_chars < 10:
        raise ScannedPDFError(
            f"PDF '{file_path.name}' ({total_pages} page(s)) contains no extractable text "
            "and appears to be a scanned or image-only PDF.",
            hint=(
                "Run OCR on this PDF first (for example using `ocrmypdf` or Tesseract) "
                "to embed a searchable text layer, then re-run SmartCLI."
            ),
        )

    full_text = "\n\n".join(
        f"[Page {p.page_number}]\n{p.text}" for p in pages if p.text
    ).strip()

    words = full_text.split()
    return DocumentContent(
        source_name=file_path.name,
        file_type="pdf",
        text=full_text,
        pages=pages,
        page_count=total_pages,
        word_count=len(words),
        char_count=len(full_text),
        metadata={"pdf_pages": total_pages},
    )
