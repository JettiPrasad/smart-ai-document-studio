"""Tests for document loaders (PDF, DOCX, TXT, MD, CSV, and error cases)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from docx import Document
from pypdf.errors import PdfReadError

from smartcli.document.loader import load_document, load_raw_text
from smartcli.utils.errors import DocumentError, ScannedPDFError


def test_load_txt_and_markdown(tmp_path: Path) -> None:
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("Hello SmartCLI.\nSecond line here.", encoding="utf-8")
    txt_doc = load_document(txt_file)
    assert txt_doc.file_type == "txt"
    assert txt_doc.word_count == 5
    assert "Hello SmartCLI." in txt_doc.text

    md_file = tmp_path / "report.md"
    md_file.write_text("# Title\nIntro text.\n\n## Section 2\nDetails here.", encoding="utf-8")
    md_doc = load_document(md_file)
    assert md_doc.file_type == "md"
    assert md_doc.page_count == 2
    assert md_doc.pages[1].section_title == "Section 2"


def test_load_csv(tmp_path: Path) -> None:
    csv_file = tmp_path / "metrics.csv"
    csv_file.write_text("Name,Revenue\nAcme,1000\nBeta,2000\n", encoding="utf-8")
    doc = load_document(csv_file)
    assert doc.file_type == "csv"
    assert doc.metadata["row_count"] == 2
    assert "Name=Acme; Revenue=1000" in doc.text


def test_load_docx_with_headings_and_table(tmp_path: Path) -> None:
    docx_file = tmp_path / "sample.docx"
    word_doc = Document()
    word_doc.add_heading("Project Plan", level=1)
    word_doc.add_paragraph("Phase 1 begins in May 2026.")
    table = word_doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Owner"
    table.cell(0, 1).text = "Budget"
    table.cell(1, 0).text = "Alice"
    table.cell(1, 1).text = "$50,000"
    word_doc.save(str(docx_file))

    loaded = load_document(docx_file)
    assert loaded.file_type == "docx"
    assert "# Project Plan" in loaded.text
    assert "Phase 1 begins in May 2026." in loaded.text
    assert "Alice | $50,000" in loaded.text


def test_load_empty_and_unsupported_files(tmp_path: Path) -> None:
    empty_txt = tmp_path / "empty.txt"
    empty_txt.write_text("   \n  ", encoding="utf-8")
    with pytest.raises(DocumentError, match="empty"):
        load_document(empty_txt)

    bad_ext = tmp_path / "image.png"
    bad_ext.write_bytes(b"\x89PNG\r\n")
    with pytest.raises(DocumentError, match="Unsupported file format"):
        load_document(bad_ext)

    with pytest.raises(DocumentError, match="File not found"):
        load_document(tmp_path / "does_not_exist.txt")


def test_load_raw_text_empty_raises() -> None:
    with pytest.raises(DocumentError, match="empty"):
        load_raw_text("   ")


def test_pdf_extraction_success(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pdf_file = tmp_path / "sample.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 mock")

    page1 = MagicMock()
    page1.extract_text.return_value = "Page one executive overview text."
    page2 = MagicMock()
    page2.extract_text.return_value = "Page two financial results and risks."
    fake_reader = SimpleNamespace(is_encrypted=False, pages=[page1, page2])

    monkeypatch.setattr("smartcli.document.pdf_reader.PdfReader", lambda _: fake_reader)
    doc = load_document(pdf_file)
    assert doc.file_type == "pdf"
    assert doc.page_count == 2
    assert "[Page 1]" in doc.text
    assert "[Page 2]" in doc.text


def test_pdf_scanned_detection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pdf_file = tmp_path / "scanned.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 scanned")

    page1 = MagicMock()
    page1.extract_text.return_value = "   "
    fake_reader = SimpleNamespace(is_encrypted=False, pages=[page1])

    monkeypatch.setattr("smartcli.document.pdf_reader.PdfReader", lambda _: fake_reader)
    with pytest.raises(ScannedPDFError, match="scanned") as exc_info:
        load_document(pdf_file)
    assert exc_info.value.hint is not None and "OCR" in exc_info.value.hint


def test_pdf_encrypted_and_corrupted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pdf_file = tmp_path / "locked.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 locked")

    fake_locked = MagicMock()
    fake_locked.is_encrypted = True
    fake_locked.decrypt.return_value = 0
    monkeypatch.setattr("smartcli.document.pdf_reader.PdfReader", lambda _: fake_locked)
    with pytest.raises(DocumentError, match="password-protected"):
        load_document(pdf_file)

    def raise_corrupt(_: str) -> None:
        raise PdfReadError("broken xref")

    monkeypatch.setattr("smartcli.document.pdf_reader.PdfReader", raise_corrupt)
    with pytest.raises(DocumentError, match="Unable to read PDF"):
        load_document(pdf_file)
