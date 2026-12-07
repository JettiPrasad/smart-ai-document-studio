"""Comprehensive document analyzer combining executive summary and structured extraction."""

from __future__ import annotations

from smartcli.ai.provider import LLMProvider
from smartcli.core.extractor import extract_structured_data
from smartcli.core.summarizer import summarize_document
from smartcli.models.schemas import AnalysisResult, DocumentContent, SummaryLength, SummaryMode


def analyze_document(
    document: DocumentContent,
    provider: LLMProvider,
    chunk_size: int = 6000,
    chunk_overlap: int = 400,
) -> AnalysisResult:
    """Run executive summarization and structured extraction on a document."""
    summary_res = summarize_document(
        document=document,
        provider=provider,
        mode=SummaryMode.EXECUTIVE,
        length=SummaryLength.MEDIUM,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    extract_res = extract_structured_data(
        document=document,
        provider=provider,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    return AnalysisResult(
        source=document.source_name,
        file_type=document.file_type,
        page_count=document.page_count,
        word_count=document.word_count,
        executive_summary=summary_res.summary,
        extracted_data=extract_res.data,
        model_used=provider.model_name,
    )
