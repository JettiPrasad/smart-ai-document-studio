"""Terminal rendering and safe file output utilities."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from smartcli.models.schemas import (
    AnalysisResult,
    ExtractionResult,
    OutputFormat,
    QAResult,
    SummaryResult,
)
from smartcli.utils.errors import SmartCLIError
from smartcli.utils.validators import validate_output_path

console = Console()
error_console = Console(stderr=True)


def print_error(err: SmartCLIError) -> None:
    """Render a clean, user-friendly error message without stack traces."""
    body = f"[bold red]Error:[/bold red] {err.message}"
    if err.hint:
        body += f"\n[yellow]Hint:[/yellow] {err.hint}"
    error_console.print(Panel(body, title="SmartCLI", border_style="red", expand=False))


def write_output_file(content: str, output_path: str | Path, overwrite: bool = False) -> Path:
    """Safely write content to an output file, creating parent directories if needed."""
    target = validate_output_path(output_path, overwrite=overwrite)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


def format_summary_text(result: SummaryResult, fmt: OutputFormat) -> str:
    """Format a SummaryResult as Markdown, JSON, or plain text."""
    if fmt == OutputFormat.JSON:
        return json.dumps(result.model_dump(mode="json"), indent=2, ensure_ascii=False)
    if fmt == OutputFormat.TEXT:
        return (
            f"Source: {result.source}\n"
            f"Mode: {result.mode.value} | Length: {result.length.value}\n\n"
            f"{result.summary}\n"
        )
    # Default: Markdown
    return (
        f"# Summary: {result.source}\n\n"
        f"- **Mode:** {result.mode.value}\n"
        f"- **Length:** {result.length.value}\n"
        f"- **Chunks processed:** {result.chunks_processed}\n\n"
        f"{result.summary}\n"
    )


def format_extraction_text(result: ExtractionResult, fmt: OutputFormat) -> str:
    """Format an ExtractionResult as JSON (default for extract) or Markdown."""
    if fmt == OutputFormat.MARKDOWN:
        pretty_json = json.dumps(result.data, indent=2, ensure_ascii=False)
        missing = ", ".join(result.missing_fields) if result.missing_fields else "None"
        return (
            f"# Extracted Data: {result.source}\n\n"
            f"- **Schema Type:** {result.schema_type}\n"
            f"- **Missing / Unavailable Fields:** {missing}\n\n"
            f"```json\n{pretty_json}\n```\n"
        )
    return json.dumps(result.data, indent=2, ensure_ascii=False)


def format_qa_text(result: QAResult, fmt: OutputFormat) -> str:
    """Format a QAResult as Markdown, JSON, or plain text."""
    if fmt == OutputFormat.JSON:
        return json.dumps(result.model_dump(mode="json"), indent=2, ensure_ascii=False)
    citations_block = "\n".join(f"- {c}" for c in result.citations) if result.citations else "- None"
    if fmt == OutputFormat.TEXT:
        return (
            f"Question: {result.question}\n"
            f"Found in document: {result.found_in_document}\n\n"
            f"Answer:\n{result.answer}\n\n"
            f"Sources:\n{citations_block}\n"
        )
    return (
        f"# Q&A: {result.source}\n\n"
        f"**Question:** {result.question}\n\n"
        f"**Answer:**\n\n{result.answer}\n\n"
        f"**References:**\n{citations_block}\n"
    )


def format_analysis_text(result: AnalysisResult, fmt: OutputFormat) -> str:
    """Format an AnalysisResult as Markdown or JSON."""
    if fmt == OutputFormat.JSON:
        return json.dumps(result.model_dump(mode="json"), indent=2, ensure_ascii=False)
    pretty_json = json.dumps(result.extracted_data, indent=2, ensure_ascii=False)
    return (
        f"# Document Analysis: {result.source}\n\n"
        f"- **Type:** {result.file_type}\n"
        f"- **Pages / Sections:** {result.page_count}\n"
        f"- **Word Count:** {result.word_count}\n\n"
        f"## Executive Summary\n\n{result.executive_summary}\n\n"
        f"## Structured Data\n\n```json\n{pretty_json}\n```\n"
    )


def render_to_terminal(formatted_text: str, fmt: OutputFormat, title: str = "SmartCLI") -> None:
    """Display formatted output cleanly in the terminal using Rich."""
    if fmt == OutputFormat.JSON:
        # Print raw valid JSON cleanly so it can also be piped if needed
        console.print_json(formatted_text)
    elif fmt == OutputFormat.MARKDOWN:
        console.print(Panel(Markdown(formatted_text), title=title, border_style="cyan"))
    else:
        console.print(Panel(formatted_text, title=title, border_style="cyan"))
