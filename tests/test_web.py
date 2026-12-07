"""Tests for the FastAPI local web application and session isolation."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from smartcli.ai.provider import LLMProvider
from smartcli.web.app import create_app


class FakeWebProvider(LLMProvider):
    @property
    def model_name(self) -> str:
        return "gemini-4-hydrogen"

    def complete(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
        return "Web summary response from shared backend."

    def complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if "Answer the user's question" in system_prompt:
            return {
                "answer": "Web Q&A grounded answer.",
                "found_in_document": True,
                "citations": ["p. 1"],
            }
        return {
            "title": "Test Doc",
            "document_type": "report",
            "summary": "Short summary.",
            "entities": {
                "people": [],
                "organizations": ["Apex"],
                "dates": [],
                "locations": [],
                "financial_figures": [],
                "contact_info": [],
            },
            "important_facts": [],
            "key_findings": [],
            "tasks_and_action_items": [],
            "risks": [],
            "recommendations": [],
            "confidence_notes": None,
        }


def test_web_health_and_home_never_expose_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "AIza-secret-web-key")
    monkeypatch.setenv("LLM_MODEL", "gemini-4-hydrogen")
    monkeypatch.setenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")

    client = TestClient(create_app())
    home = client.get("/")
    assert home.status_code == 200
    assert "SMART AI DOCUMENT STUDIO" in home.text
    assert "Your documents, understood." in home.text
    assert "WHAT WOULD YOU LIKE TO DO?" in home.text
    # Sidebar contains only Dashboard, Documents, History / Results, Settings
    assert 'data-view="dashboard"' in home.text
    assert 'data-view="documents"' in home.text
    assert 'data-view="history"' in home.text
    assert 'data-view="settings"' in home.text
    assert 'data-view="summary-simple"' not in home.text
    assert "AIza-secret-web-key" not in home.text
    assert "smartcli_session" in home.cookies

    # Static assets load cleanly
    assert client.get("/static/css/style.css").status_code == 200
    assert client.get("/static/js/app.js").status_code == 200

    health = client.get("/health")
    assert health.status_code == 200
    data = health.json()
    assert data["status"] == "ok"
    assert data["provider"] == "Google Gemini"
    assert data["ai_configured"] is True
    assert "AIza-secret-web-key" not in health.text


def test_web_upload_isolation_operations_and_export(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("smartcli.web.routes.get_llm_provider", lambda _s=None: FakeWebProvider())
    app = create_app()

    client_a = TestClient(app)
    client_b = TestClient(app)

    # Reject unsupported extension
    bad = client_a.post("/api/upload", files={"file": ("malware.exe", b"MZ...", "application/octet-stream")})
    assert bad.status_code == 400

    # Upload valid markdown in session A
    up = client_a.post(
        "/api/upload",
        files={"file": ("report.md", b"# Report\nApex Corp achieved 99% uptime.", "text/markdown")},
    )
    assert up.status_code == 200
    up_json = up.json()
    assert up_json["loaded"] is True
    assert up_json["filename"] == "report.md"

    # Session B must NOT see Session A's document
    doc_b = client_b.get("/api/document")
    assert doc_b.status_code == 200
    assert doc_b.json()["loaded"] is False

    # Summarize, extract, ask, analyze in Session A
    s_res = client_a.post("/api/summarize", json={"mode": "simple", "length": "short"})
    assert s_res.status_code == 200
    assert "Web summary response" in s_res.json()["summary"]

    e_res = client_a.post("/api/extract", json={"mode": "predefined"})
    assert e_res.status_code == 200
    assert e_res.json()["data"]["entities"]["organizations"] == ["Apex"]

    q_res = client_a.post("/api/ask", json={"question": "What happened?"})
    assert q_res.status_code == 200
    assert q_res.json()["citations"] == ["p. 1"]

    a_res = client_a.post("/api/analyze")
    assert a_res.status_code == 200
    assert "executive_summary" in a_res.json()

    # History recorded operations
    hist = client_a.get("/api/history")
    assert hist.status_code == 200
    assert len(hist.json()["history"]) >= 4

    # Export CSV & JSON
    exp_csv = client_a.post(
        "/api/export",
        json={"format": "csv", "title": "test_export", "content_json": {"company": "Apex"}},
    )
    assert exp_csv.status_code == 200
    assert "Field,Value" in exp_csv.text

    # Delete document
    del_res = client_a.delete("/api/document")
    assert del_res.status_code == 200
    assert client_a.get("/api/document").json()["loaded"] is False


def test_web_upload_formats_limits_and_zero_gemini_calls(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from docx import Document

    # Ensure Gemini is NEVER called during upload
    def fail_if_gemini_called(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("Gemini API must not be called during document upload!")

    monkeypatch.setattr("smartcli.ai.client.get_llm_provider", fail_if_gemini_called)
    monkeypatch.setattr("smartcli.web.routes.get_llm_provider", fail_if_gemini_called)

    client = TestClient(create_app())

    # 1. Valid small PDF (mocked PdfReader)
    page1 = MagicMock()
    page1.extract_text.return_value = "Drought in hydrology refers to prolonged water deficit."
    fake_reader = SimpleNamespace(is_encrypted=False, pages=[page1])
    monkeypatch.setattr("smartcli.document.pdf_reader.PdfReader", lambda _: fake_reader)

    pdf_res = client.post(
        "/api/upload",
        files={"file": ("Drought in hydrology.pdf", b"%PDF-1.4 sample", "application/pdf")},
    )
    assert pdf_res.status_code == 200
    pdf_data = pdf_res.json()
    assert pdf_data["loaded"] is True
    assert pdf_data["filename"] == "Drought_in_hydrology.pdf"
    assert pdf_data["file_type"] == "pdf"
    assert pdf_data["page_count"] == 1
    assert pdf_data["word_count"] > 0

    # Verify session state reflects the PDF
    doc_state = client.get("/api/document").json()
    assert doc_state["loaded"] is True
    assert doc_state["filename"] == "Drought_in_hydrology.pdf"

    # 2. Valid DOCX
    docx_buf = io.BytesIO()
    d = Document()
    d.add_paragraph("Hydrology DOCX content.")
    d.save(docx_buf)
    docx_res = client.post(
        "/api/upload",
        files={
            "file": (
                "notes.docx",
                docx_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx_res.status_code == 200
    assert docx_res.json()["file_type"] == "docx"

    # 3. Valid TXT
    txt_res = client.post(
        "/api/upload",
        files={"file": ("readme.txt", b"Plain text hydrology notes.", "text/plain")},
    )
    assert txt_res.status_code == 200
    assert txt_res.json()["file_type"] == "txt"

    # 4. Empty file
    empty_res = client.post(
        "/api/upload",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty_res.status_code == 400

    # 5. Corrupted PDF
    from pypdf.errors import PdfReadError

    def raise_corrupt(_: str) -> None:
        raise PdfReadError("corrupted xref")

    monkeypatch.setattr("smartcli.document.pdf_reader.PdfReader", raise_corrupt)
    corrupt_res = client.post(
        "/api/upload",
        files={"file": ("broken.pdf", b"not-a-pdf", "application/pdf")},
    )
    assert corrupt_res.status_code == 400

    # 6. Oversized file exceeding SMARTCLI_MAX_UPLOAD_MB
    monkeypatch.setenv("SMARTCLI_MAX_UPLOAD_MB", "1")
    big_bytes = b"A" * (1024 * 1024 + 10)
    big_res = client.post(
        "/api/upload",
        files={"file": ("huge.txt", big_bytes, "text/plain")},
    )
    assert big_res.status_code == 413
