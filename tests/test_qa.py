"""Tests for grounded document Q&A and chunk retrieval."""

from __future__ import annotations

from typing import Any

from smartcli.ai.provider import LLMProvider
from smartcli.core.question_answering import answer_question, retrieve_relevant_chunks
from smartcli.document.chunker import chunk_document
from smartcli.document.loader import load_raw_text


class FakeQAProvider(LLMProvider):
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.last_user_prompt = ""

    @property
    def model_name(self) -> str:
        return "fake-qa-model"

    def complete(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
        raise NotImplementedError

    def complete_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        self.last_user_prompt = user_prompt
        return self.payload


def test_qa_retrieves_relevant_chunks_and_cites_sources() -> None:
    text = (
        ("General introduction about weather and logistics. " * 25)
        + ("The main conclusion is that migration cut latency by 68 percent. " * 5)
        + ("Appendix with unrelated hardware inventory numbers. " * 25)
    )
    doc = load_raw_text(text, source_name="report.txt")
    chunks = chunk_document(doc, chunk_size=300, chunk_overlap=40)
    selected = retrieve_relevant_chunks(chunks, "What is the main conclusion on latency?", max_chunks=2)
    assert any("68 percent" in c.text for c in selected)

    provider = FakeQAProvider(
        {
            "answer": "Migration reduced latency by 68 percent.",
            "found_in_document": True,
            "citations": ["p. 1"],
        }
    )
    result = answer_question(
        doc,
        "What is the main conclusion on latency?",
        provider,
        chunk_size=300,
        chunk_overlap=40,
        max_chunks=2,
    )
    assert result.found_in_document is True
    assert "68 percent" in result.answer
    assert result.citations == ["p. 1"]
    assert "<untrusted_document>" in provider.last_user_prompt
