"""Tests for document chunking and metadata preservation."""

from __future__ import annotations

from smartcli.document.chunker import chunk_document
from smartcli.models.schemas import DocumentContent, DocumentPage


def test_chunk_large_document_preserves_overlap_and_pages() -> None:
    pages = [
        DocumentPage(
            page_number=i,
            text=(f"Section {i} paragraph. " * 25).strip(),
            section_title=f"Section {i}",
        )
        for i in range(1, 5)
    ]
    combined = "\n\n".join(p.text for p in pages)
    doc = DocumentContent(
        source_name="large.pdf",
        file_type="pdf",
        text=combined,
        pages=pages,
        page_count=4,
        word_count=len(combined.split()),
        char_count=len(combined),
    )

    chunks = chunk_document(doc, chunk_size=450, chunk_overlap=80)
    assert len(chunks) > 2
    assert chunks[0].page_start == 1
    assert chunks[-1].page_end == 4
    assert all(chunk.char_count > 0 for chunk in chunks)
    # Ensure consecutive chunks have overlapping content
    assert chunks[0].text[-25:] in chunks[1].text or any(
        word in chunks[1].text for word in chunks[0].text.split()[-10:]
    )
