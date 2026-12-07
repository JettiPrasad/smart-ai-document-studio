"""Tests for simple, detailed, executive, and hierarchical summarization."""

from __future__ import annotations

from smartcli.ai.provider import LLMProvider
from smartcli.core.summarizer import summarize_document
from smartcli.document.loader import load_raw_text
from smartcli.models.schemas import SummaryLength, SummaryMode


class FakeSummaryProvider(LLMProvider):
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    @property
    def model_name(self) -> str:
        return "fake-model"

    def complete(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
        self.calls.append((system_prompt, user_prompt))
        if "combining partial summaries" in system_prompt:
            return "Unified hierarchical summary of all sections."
        return "Concise summary output."


def test_simple_and_detailed_summarization() -> None:
    doc = load_raw_text("Short technical report about cloud migration and cost reduction.")
    provider = FakeSummaryProvider()

    simple = summarize_document(doc, provider, mode=SummaryMode.SIMPLE, length=SummaryLength.SHORT)
    assert simple.mode == SummaryMode.SIMPLE
    assert simple.chunks_processed == 1
    assert "SIMPLE summary" in provider.calls[0][0]

    detailed = summarize_document(doc, provider, mode=SummaryMode.DETAILED, length=SummaryLength.LONG)
    assert detailed.mode == SummaryMode.DETAILED
    assert "DETAILED summary" in provider.calls[1][0]


def test_hierarchical_summarization_for_large_document() -> None:
    large_text = ("This is a detailed paragraph about system architecture and security. " * 30).strip()
    doc = load_raw_text(large_text, source_name="big_report.txt")
    provider = FakeSummaryProvider()

    result = summarize_document(
        doc,
        provider,
        mode=SummaryMode.EXECUTIVE,
        chunk_size=300,
        chunk_overlap=50,
    )
    assert result.chunks_processed > 1
    assert result.summary == "Unified hierarchical summary of all sections."
    assert len(provider.calls) == result.chunks_processed + 1
