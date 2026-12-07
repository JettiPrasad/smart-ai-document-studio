"""Intelligent summarization with hierarchical map-reduce for large documents."""

from __future__ import annotations

from smartcli.ai.prompts import build_reduce_summary_prompts, build_summary_prompts
from smartcli.ai.provider import LLMProvider
from smartcli.document.chunker import chunk_document
from smartcli.models.schemas import DocumentContent, SummaryLength, SummaryMode, SummaryResult


def summarize_document(
    document: DocumentContent,
    provider: LLMProvider,
    mode: SummaryMode = SummaryMode.SIMPLE,
    length: SummaryLength = SummaryLength.MEDIUM,
    chunk_size: int = 6000,
    chunk_overlap: int = 400,
) -> SummaryResult:
    """Summarize a document using direct or hierarchical map-reduce strategy."""
    chunks = chunk_document(document, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    if not chunks:
        raise ValueError("Document produced no text chunks to summarize.")

    if len(chunks) == 1:
        system_prompt, user_prompt = build_summary_prompts(
            text=chunks[0].text,
            mode=mode,
            length=length,
            location_label=chunks[0].location_label,
        )
        final_summary = provider.complete(system_prompt, user_prompt)
    else:
        # Map phase: summarize each chunk while preserving location context
        partial_summaries: list[str] = []
        for chunk in chunks:
            sys_p, usr_p = build_summary_prompts(
                text=chunk.text,
                mode=mode,
                length=SummaryLength.SHORT,
                location_label=chunk.location_label,
            )
            partial = provider.complete(sys_p, usr_p)
            partial_summaries.append(f"[{chunk.location_label}]\n{partial}")

        # Reduce phase: combine partial summaries into final cohesive summary
        reduce_sys, reduce_usr = build_reduce_summary_prompts(
            chunk_summaries=partial_summaries,
            mode=mode,
            length=length,
        )
        final_summary = provider.complete(reduce_sys, reduce_usr)

    return SummaryResult(
        source=document.source_name,
        mode=mode,
        length=length,
        summary=final_summary,
        word_count=len(final_summary.split()),
        chunks_processed=len(chunks),
        model_used=provider.model_name,
    )
