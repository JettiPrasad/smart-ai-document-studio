"""Pydantic models and data structures for Smart Assistant CLI."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class SummaryMode(str, Enum):
    """Supported summarization modes."""

    SIMPLE = "simple"
    DETAILED = "detailed"
    EXECUTIVE = "executive"


class SummaryLength(str, Enum):
    """Configurable target lengths for summaries."""

    SHORT = "short"
    MEDIUM = "medium"
    LONG = "long"


class OutputFormat(str, Enum):
    """Supported output formats."""

    MARKDOWN = "markdown"
    JSON = "json"
    TEXT = "text"


class DocumentPage(BaseModel):
    """Represents a single page or logical section of a loaded document."""

    page_number: int = Field(..., ge=1)
    text: str
    section_title: str | None = None


class DocumentContent(BaseModel):
    """Normalized representation of an extracted document."""

    source_name: str
    file_type: str
    text: str
    pages: list[DocumentPage] = Field(default_factory=list)
    page_count: int = Field(default=1, ge=1)
    word_count: int = Field(default=0, ge=0)
    char_count: int = Field(default=0, ge=0)
    metadata: dict[str, Any] = Field(default_factory=dict)


class DocumentChunk(BaseModel):
    """A context-preserving chunk of a document with source location metadata."""

    index: int = Field(..., ge=0)
    text: str
    page_start: int = Field(default=1, ge=1)
    page_end: int = Field(default=1, ge=1)
    section_hint: str | None = None
    char_count: int = Field(default=0, ge=0)

    @property
    def location_label(self) -> str:
        """Human-readable page/section reference."""
        page_label = (
            f"p. {self.page_start}"
            if self.page_start == self.page_end
            else f"pp. {self.page_start}-{self.page_end}"
        )
        if self.section_hint:
            return f"{page_label} ({self.section_hint})"
        return page_label


class SummaryResult(BaseModel):
    """Result of a summarization operation."""

    source: str
    mode: SummaryMode
    length: SummaryLength
    summary: str
    word_count: int = Field(default=0, ge=0)
    chunks_processed: int = Field(default=1, ge=1)
    model_used: str = ""


class ExtractedEntities(BaseModel):
    """Standard named entities extracted from a document."""

    people: list[str] = Field(default_factory=list)
    organizations: list[str] = Field(default_factory=list)
    dates: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    financial_figures: list[str] = Field(default_factory=list)
    contact_info: list[str] = Field(default_factory=list)


class PredefinedExtraction(BaseModel):
    """Default structured extraction schema."""

    title: str | None = None
    document_type: str | None = None
    summary: str | None = None
    entities: ExtractedEntities = Field(default_factory=ExtractedEntities)
    important_facts: list[str] = Field(default_factory=list)
    key_findings: list[str] = Field(default_factory=list)
    tasks_and_action_items: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    confidence_notes: str | None = None


class ExtractionResult(BaseModel):
    """Result of a structured data extraction operation."""

    source: str
    schema_type: str  # "predefined", "custom_fields", or "custom_schema"
    data: dict[str, Any]
    missing_fields: list[str] = Field(default_factory=list)
    chunks_processed: int = Field(default=1, ge=1)
    model_used: str = ""


class QAResult(BaseModel):
    """Result of a grounded question-answering operation."""

    source: str
    question: str
    answer: str
    found_in_document: bool = True
    citations: list[str] = Field(default_factory=list)
    chunks_searched: int = Field(default=1, ge=1)
    model_used: str = ""


class AnalysisResult(BaseModel):
    """Comprehensive document analysis combining summary and structured extraction."""

    source: str
    file_type: str
    page_count: int
    word_count: int
    executive_summary: str
    extracted_data: dict[str, Any]
    model_used: str = ""
