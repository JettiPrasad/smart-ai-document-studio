"""Tests for structured data extraction and JSON schema validation."""

from __future__ import annotations

from typing import Any

import pytest

from smartcli.ai.provider import LLMProvider
from smartcli.core.extractor import extract_structured_data
from smartcli.document.loader import load_raw_text
from smartcli.utils.errors import AIProviderError


class FakeExtractProvider(LLMProvider):
    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self._responses = list(responses)

    @property
    def model_name(self) -> str:
        return "fake-json-model"

    def complete(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
        raise NotImplementedError

    def complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if not self._responses:
            return {}
        return self._responses.pop(0)


def test_predefined_extraction_and_validation() -> None:
    doc = load_raw_text("Acme Corp reported $2M revenue on 2026-05-01. Owner: Jane Doe.")
    provider = FakeExtractProvider(
        [
            {
                "title": "Acme Q2 Update",
                "document_type": "financial_report",
                "summary": "Acme reported $2M revenue.",
                "entities": {
                    "people": ["Jane Doe"],
                    "organizations": ["Acme Corp"],
                    "dates": ["2026-05-01"],
                    "locations": [],
                    "financial_figures": ["$2M"],
                    "contact_info": [],
                },
                "important_facts": ["Revenue reached $2M"],
                "key_findings": [],
                "tasks_and_action_items": [],
                "risks": [],
                "recommendations": [],
                "confidence_notes": None,
            }
        ]
    )

    result = extract_structured_data(doc, provider)
    assert result.schema_type == "predefined"
    assert result.data["title"] == "Acme Q2 Update"
    assert result.data["entities"]["people"] == ["Jane Doe"]
    assert "risks" in result.missing_fields


def test_custom_fields_extraction_across_chunks() -> None:
    long_text = ("Company: Apex Corp. Revenue: $1.2M. " * 15) + ("Risk: Vendor lock-in. " * 15)
    doc = load_raw_text(long_text)
    provider = FakeExtractProvider(
        [
            {"company": "Apex Corp", "revenue": "$1.2M", "risks": None},
            {"company": "Apex Corp", "revenue": None, "risks": ["Vendor lock-in"], "deadline": None},
        ]
    )

    result = extract_structured_data(
        doc,
        provider,
        fields=["company", "revenue", "risks", "deadline"],
        chunk_size=300,
        chunk_overlap=50,
    )
    assert result.schema_type == "custom_fields"
    assert result.data["company"] == "Apex Corp"
    assert result.data["revenue"] == "$1.2M"
    assert result.data["risks"] == ["Vendor lock-in"]
    assert result.data["deadline"] is None
    assert "deadline" in result.missing_fields


def test_custom_schema_extraction_fills_missing_properties() -> None:
    doc = load_raw_text("Client: Northstar. Budget: $50,000.")
    schema = {
        "type": "object",
        "properties": {
            "client_name": {"type": "string"},
            "total_budget": {"type": "string"},
            "missing_prop": {"type": "string"},
        },
    }
    provider = FakeExtractProvider([{"client_name": "Northstar", "total_budget": "$50,000"}])

    result = extract_structured_data(doc, provider, custom_schema=schema)
    assert result.schema_type == "custom_schema"
    assert result.data["missing_prop"] is None
    assert "missing_prop" in result.missing_fields


def test_predefined_extraction_invalid_schema_raises() -> None:
    doc = load_raw_text("Some text.")
    # 'entities' must be an object, not a string
    provider = FakeExtractProvider([{"entities": "invalid_string_instead_of_dict"}])
    with pytest.raises(AIProviderError, match="schema validation"):
        extract_structured_data(doc, provider)
