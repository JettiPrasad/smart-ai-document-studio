"""Context-aware, grounded document question answering."""

from __future__ import annotations

import re

from smartcli.ai.prompts import build_qa_prompts
from smartcli.ai.provider import LLMProvider
from smartcli.document.chunker import chunk_document
from smartcli.models.schemas import DocumentChunk, DocumentContent, QAResult

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "about",
    "what", "which", "who", "whom", "when", "where", "why", "how", "does",
    "do", "did", "can", "could", "would", "should", "this", "that", "these",
    "those", "and", "or", "but", "if", "not", "all", "any", "document",
}


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [t for t in tokens if t not in STOPWORDS and len(t) > 1]


def retrieve_relevant_chunks(
    chunks: list[DocumentChunk],
    question: str,
    max_chunks: int = 5,
) -> list[DocumentChunk]:
    """Select the most relevant chunks for a question while preserving document order."""
    if len(chunks) <= max_chunks:
        return chunks

    q_tokens = set(_tokenize(question))
    if not q_tokens:
        return chunks[:max_chunks]

    scored: list[tuple[int, int, DocumentChunk]] = []
    for chunk in chunks:
        chunk_lower = chunk.text.lower()
        score = sum(chunk_lower.count(tok) for tok in q_tokens)
        # Bonus for matching distinct query terms
        distinct_hits = sum(1 for tok in q_tokens if tok in chunk_lower)
        total_score = score + (distinct_hits * 3)
        scored.append((total_score, chunk.index, chunk))

    # Pick top max_chunks by score, then sort back into original document order
    scored.sort(key=lambda item: (-item[0], item[1]))
    selected = [item[2] for item in scored[:max_chunks]]
    selected.sort(key=lambda c: c.index)
    return selected


def answer_question(
    document: DocumentContent,
    question: str,
    provider: LLMProvider,
    chunk_size: int = 6000,
    chunk_overlap: int = 400,
    max_chunks: int = 5,
) -> QAResult:
    """Answer a question strictly grounded in the supplied document."""
    cleaned_q = question.strip()
    if not cleaned_q:
        raise ValueError("Question must not be empty.")

    chunks = chunk_document(document, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    relevant = retrieve_relevant_chunks(chunks, cleaned_q, max_chunks=max_chunks)

    context_pairs = [(chunk.location_label, chunk.text) for chunk in relevant]
    sys_p, usr_p = build_qa_prompts(cleaned_q, context_pairs)
    raw = provider.complete_json(sys_p, usr_p)

    answer = str(raw.get("answer") or "Not found in the document.").strip()
    found = bool(raw.get("found_in_document", True))
    citations_raw = raw.get("citations") or []
    citations = [str(c).strip() for c in citations_raw if str(c).strip()]

    return QAResult(
        source=document.source_name,
        question=cleaned_q,
        answer=answer,
        found_in_document=found,
        citations=citations,
        chunks_searched=len(relevant),
        model_used=provider.model_name,
    )
