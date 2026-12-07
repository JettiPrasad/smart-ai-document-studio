"""Context-preserving document chunker with page and section metadata."""

from __future__ import annotations

from smartcli.models.schemas import DocumentChunk, DocumentContent


def _find_split_point(text: str, max_len: int) -> int:
    """Find a clean split index <= max_len, preferring paragraph or sentence boundaries."""
    if len(text) <= max_len:
        return len(text)

    window = text[:max_len]
    min_acceptable = max(1, max_len // 2)

    for sep in ("\n\n", "\n", ". ", "? ", "! ", " "):
        idx = window.rfind(sep)
        if idx >= min_acceptable:
            return idx + len(sep)

    return max_len


def chunk_document(
    document: DocumentContent,
    chunk_size: int = 6000,
    chunk_overlap: int = 400,
) -> list[DocumentChunk]:
    """Split a DocumentContent into overlapping chunks while preserving page/section refs."""
    if chunk_size < 100:
        raise ValueError("chunk_size must be at least 100 characters.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and less than chunk_size.")

    # Build a flat character stream with page spans so we can map any slice back to pages
    segments: list[tuple[int, int, int, str | None]] = []
    parts: list[str] = []
    cursor = 0

    pages = document.pages or []
    if not pages:
        text = document.text.strip()
        if not text:
            return []
        segments.append((0, len(text), 1, None))
        combined = text
    else:
        for page in pages:
            page_text = page.text.strip()
            if not page_text:
                continue
            prefix = f"[Page {page.page_number}]\n" if document.file_type == "pdf" else ""
            block = f"{prefix}{page_text}"
            if parts:
                parts.append("\n\n")
                cursor += 2
            start = cursor
            parts.append(block)
            cursor += len(block)
            segments.append((start, cursor, page.page_number, page.section_title))
        combined = "".join(parts)

    if not combined.strip():
        return []

    chunks: list[DocumentChunk] = []
    pos = 0
    total_len = len(combined)

    while pos < total_len:
        remaining = combined[pos:]
        split_len = _find_split_point(remaining, chunk_size)
        end_pos = pos + split_len
        chunk_text = combined[pos:end_pos].strip()

        if chunk_text:
            overlapping_pages = [
                (p_num, sec)
                for s_start, s_end, p_num, sec in segments
                if s_end > pos and s_start < end_pos
            ]
            page_start = overlapping_pages[0][0] if overlapping_pages else 1
            page_end = overlapping_pages[-1][0] if overlapping_pages else page_start
            section_hint = next((sec for _, sec in overlapping_pages if sec), None)

            chunks.append(
                DocumentChunk(
                    index=len(chunks),
                    text=chunk_text,
                    page_start=page_start,
                    page_end=page_end,
                    section_hint=section_hint,
                    char_count=len(chunk_text),
                )
            )

        if end_pos >= total_len:
            break

        next_pos = end_pos - chunk_overlap
        pos = next_pos if next_pos > pos else end_pos

    return chunks
