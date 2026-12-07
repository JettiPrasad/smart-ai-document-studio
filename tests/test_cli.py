"""End-to-end CLI command tests using Typer's CliRunner and a mocked LLM provider."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from smartcli.ai.provider import LLMProvider
from smartcli.cli import app

runner = CliRunner()


class MockCLIProvider(LLMProvider):
    @property
    def model_name(self) -> str:
        return "mock-cli-model"

    def complete(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
        return "Mocked summary response for CLI testing."

    def complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if "Answer the user's question" in system_prompt:
            return {
                "answer": "The main conclusion is to adopt cross-region replicas.",
                "found_in_document": True,
                "citations": ["p. 1"],
            }
        return {
            "company": "Apex Logistics",
            "date": "2026-10-15",
            "title": "Sample Report",
            "document_type": "report",
            "summary": "Cloud migration report.",
            "entities": {
                "people": ["Priya Nair"],
                "organizations": ["Apex Logistics"],
                "dates": ["2026-10-15"],
                "locations": [],
                "financial_figures": ["$1,250,000"],
                "contact_info": [],
            },
            "important_facts": [],
            "key_findings": [],
            "tasks_and_action_items": [],
            "risks": [],
            "recommendations": [],
            "confidence_notes": None,
        }


def test_cli_help() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "summarize" in result.stdout
    assert "extract" in result.stdout
    assert "ask" in result.stdout
    assert "analyze" in result.stdout
    assert "text" in result.stdout


def test_cli_missing_api_key_fails_cleanly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    doc = tmp_path / "notes.txt"
    doc.write_text("Some sample notes.", encoding="utf-8")
    monkeypatch.setenv("LLM_API_KEY", "")

    result = runner.invoke(app, ["summarize", str(doc)])
    assert result.exit_code == 2
    assert "LLM_API_KEY" in result.output


def test_cli_summarize_extract_ask_analyze_and_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = tmp_path / "notes.txt"
    doc.write_text("Apex Logistics migration report dated 2026-10-15.", encoding="utf-8")
    monkeypatch.setattr("smartcli.cli.get_llm_provider", lambda _settings=None: MockCLIProvider())

    # summarize -> file output
    summary_out = tmp_path / "summary.md"
    res_sum = runner.invoke(
        app, ["summarize", str(doc), "--mode", "simple", "--output", str(summary_out)]
    )
    assert res_sum.exit_code == 0
    assert summary_out.exists()
    assert "Mocked summary response" in summary_out.read_text(encoding="utf-8")

    # extract --fields -> json file output
    extract_out = tmp_path / "extracted.json"
    res_ext = runner.invoke(
        app,
        [
            "extract",
            str(doc),
            "--fields",
            "company,date",
            "--format",
            "json",
            "--output",
            str(extract_out),
        ],
    )
    assert res_ext.exit_code == 0
    parsed = json.loads(extract_out.read_text(encoding="utf-8"))
    assert parsed == {"company": "Apex Logistics", "date": "2026-10-15"}

    # ask
    res_ask = runner.invoke(app, ["ask", str(doc), "What is the main conclusion?"])
    assert res_ask.exit_code == 0
    assert "cross-region replicas" in res_ask.stdout

    # analyze
    res_analyze = runner.invoke(app, ["analyze", str(doc)])
    assert res_analyze.exit_code == 0
    assert "Document Analysis" in res_analyze.stdout

    # text
    res_text = runner.invoke(app, ["text", "Inline paragraph to simplify.", "--mode", "simple"])
    assert res_text.exit_code == 0
    assert "Mocked summary response" in res_text.stdout
