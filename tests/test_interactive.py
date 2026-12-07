"""Tests for the interactive Rich terminal dashboard."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from typer.testing import CliRunner

from smartcli.ai.provider import LLMProvider
from smartcli.cli import app
from smartcli.interactive import run_interactive_dashboard

runner = CliRunner()


class FakeInteractiveProvider(LLMProvider):
    @property
    def model_name(self) -> str:
        return "gemini-4-hydrogen"

    def complete(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
        return "Interactive summary output."

    def complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if "Answer the user's question" in system_prompt:
            return {
                "answer": "Grounded answer from interactive Q&A.",
                "found_in_document": True,
                "citations": ["p. 1"],
            }
        return {
            "title": "Sample PDF",
            "document_type": "report",
            "summary": "PDF summary.",
            "entities": {
                "people": [],
                "organizations": ["Apex Logistics"],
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


def test_smartcli_no_args_launches_interactive_dashboard(monkeypatch: pytest.MonkeyPatch) -> None:
    called = {"count": 0}
    monkeypatch.setattr(
        "smartcli.interactive.run_interactive_dashboard",
        lambda: called.__setitem__("count", called["count"] + 1),
    )
    res = runner.invoke(app, [])
    assert res.exit_code == 0
    assert called["count"] == 1


def test_interactive_dashboard_full_navigation_sequence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pdf_doc = tmp_path / "report.pdf"
    pdf_doc.write_bytes(b"%PDF-1.4 mock")
    txt_doc2 = tmp_path / "notes2.txt"
    txt_doc2.write_text("Second document content.", encoding="utf-8")

    page1 = MagicMock()
    page1.extract_text.return_value = "Apex Logistics Q3 cloud migration report."
    fake_reader = SimpleNamespace(is_encrypted=False, pages=[page1])
    monkeypatch.setattr("smartcli.document.pdf_reader.PdfReader", lambda _: fake_reader)

    monkeypatch.setenv("LLM_API_KEY", "AIza-super-secret-do-not-print")
    monkeypatch.setenv("LLM_MODEL", "gemini-4-hydrogen")
    monkeypatch.setenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
    monkeypatch.setattr("smartcli.interactive.get_llm_provider", lambda _s=None: FakeInteractiveProvider())

    # Exact sequence:
    # Main menu: "99" (invalid) -> "1" (Upload) -> pdf_doc
    # Next-action menu:
    #   "1" (Quick Summary) -> Confirm export "n"
    #   "5" (Ask Questions) -> "What is this about?" -> "back"
    #   "4" (Extract Structured Data) -> "1" (Predefined) -> Confirm export "n"
    #   "8" (Back to Main Menu)
    # Main menu:
    #   "1" (Upload different doc) -> txt_doc2
    # Next-action menu:
    #   "7" (View Doc Info) -> "0" (Exit)
    prompts = iter(
        [
            "99",
            "1",
            str(pdf_doc),
            "1",
            "5",
            "What is this about?",
            "back",
            "4",
            "1",
            "8",
            "1",
            str(txt_doc2),
            "7",
            "0",
        ]
    )
    confirms = iter([False, False])  # Skip export twice

    monkeypatch.setattr("smartcli.interactive.Prompt.ask", lambda *a, **kw: next(prompts))
    monkeypatch.setattr("smartcli.interactive.Confirm.ask", lambda *a, **kw: next(confirms))

    run_interactive_dashboard()
    captured = capsys.readouterr().out

    # Welcome screen must appear ONLY ONCE
    assert captured.count("SMART AI ASSISTANT") == 1
    assert captured.count("Powered by Google Gemini AI.") == 1

    # Focused document flow and preserved state
    assert captured.count("DOCUMENT LOADED SUCCESSFULLY") == 2
    assert "WHAT WOULD YOU LIKE TO DO NEXT?" in captured
    assert "Invalid option" in captured
    assert "Interactive summary output." in captured
    assert "Grounded answer from interactive Q&A." in captured
    assert "Apex Logistics" in captured
    assert "notes2.txt" in captured
    assert "Goodbye!" in captured
    assert "AIza-super-secret-do-not-print" not in captured
