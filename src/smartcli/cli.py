"""Typer CLI definition for Smart Assistant CLI."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer

from smartcli import __version__
from smartcli.ai.client import get_llm_provider
from smartcli.config import load_settings
from smartcli.core.document_analyzer import analyze_document
from smartcli.core.extractor import extract_structured_data
from smartcli.core.question_answering import answer_question
from smartcli.core.summarizer import summarize_document
from smartcli.document.loader import load_document, load_raw_text
from smartcli.models.schemas import OutputFormat, SummaryLength, SummaryMode
from smartcli.utils.errors import SmartCLIError, ValidationError
from smartcli.utils.output import (
    console,
    error_console,
    format_analysis_text,
    format_extraction_text,
    format_qa_text,
    format_summary_text,
    print_error,
    render_to_terminal,
    write_output_file,
)
from smartcli.utils.validators import load_custom_schema, parse_fields_list, validate_output_path

app = typer.Typer(
    name="smartcli",
    help="Smart Assistant CLI — AI-powered document summarization, structured extraction, and Q&A.",
    no_args_is_help=False,
    add_completion=False,
)


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"smartcli version {__version__}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def main_callback(
    ctx: typer.Context,
    version: Optional[bool] = typer.Option(
        None,
        "--version",
        "-v",
        help="Show SmartCLI version and exit.",
        callback=_version_callback,
        is_eager=True,
    ),
) -> None:
    """Smart Assistant CLI. Run without arguments to launch the interactive terminal dashboard."""
    if ctx.invoked_subcommand is None:
        from smartcli.interactive import run_interactive_dashboard

        run_interactive_dashboard()


def _deliver_output(
    formatted_text: str,
    fmt: OutputFormat,
    output: Optional[Path],
    force: bool,
    title: str,
) -> None:
    if output is not None:
        saved_path = write_output_file(formatted_text, output, overwrite=force)
        console.print(f"[bold green]Saved output to:[/bold green] {saved_path}")
    else:
        render_to_terminal(formatted_text, fmt=fmt, title=title)


@app.command()
def summarize(
    file_path: Path = typer.Argument(..., help="Path to the document (.pdf, .docx, .txt, .md, .csv)."),
    mode: SummaryMode = typer.Option(
        SummaryMode.SIMPLE,
        "--mode",
        "-m",
        help="Summarization style: simple, detailed, or executive.",
    ),
    length: SummaryLength = typer.Option(
        SummaryLength.MEDIUM,
        "--length",
        "-l",
        help="Target summary length: short, medium, or long.",
    ),
    fmt: OutputFormat = typer.Option(
        OutputFormat.MARKDOWN,
        "--format",
        help="Output format: markdown, json, or text.",
    ),
    output: Optional[Path] = typer.Option(
        None,
        "--output",
        "-o",
        help="Write the result to a file instead of printing to the terminal.",
    ),
    force: bool = typer.Option(
        False,
        "--force",
        "-f",
        help="Overwrite the output file if it already exists.",
    ),
) -> None:
    """Generate a simple, detailed, or executive summary of a document."""
    try:
        if output is not None:
            validate_output_path(output, overwrite=force)
        settings = load_settings()
        doc = load_document(file_path)
        provider = get_llm_provider(settings)

        with error_console.status(f"[cyan]Summarizing '{doc.source_name}' ({mode.value})...[/cyan]"):
            result = summarize_document(
                document=doc,
                provider=provider,
                mode=mode,
                length=length,
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
            )

        formatted = format_summary_text(result, fmt)
        _deliver_output(formatted, fmt, output, force, title=f"Summary ({mode.value})")
    except SmartCLIError as err:
        print_error(err)
        raise typer.Exit(code=err.exit_code) from err


@app.command()
def extract(
    file_path: Path = typer.Argument(..., help="Path to the document (.pdf, .docx, .txt, .md, .csv)."),
    fields: Optional[str] = typer.Option(
        None,
        "--fields",
        help='Comma-separated custom fields to extract (e.g. "company, date, revenue, risks").',
    ),
    schema: Optional[Path] = typer.Option(
        None,
        "--schema",
        "-s",
        help="Path to a custom JSON schema file.",
    ),
    fmt: OutputFormat = typer.Option(
        OutputFormat.JSON,
        "--format",
        help="Output format: json (default) or markdown.",
    ),
    output: Optional[Path] = typer.Option(
        None,
        "--output",
        "-o",
        help="Write extracted data to a file.",
    ),
    force: bool = typer.Option(
        False,
        "--force",
        "-f",
        help="Overwrite the output file if it already exists.",
    ),
) -> None:
    """Extract structured information from a document into clean JSON."""
    try:
        if fields and schema:
            raise ValidationError("Provide either --fields or --schema, not both.")
        if output is not None:
            validate_output_path(output, overwrite=force)

        parsed_fields = parse_fields_list(fields) if fields else None
        custom_schema = load_custom_schema(schema) if schema else None

        settings = load_settings()
        doc = load_document(file_path)
        provider = get_llm_provider(settings)

        with error_console.status(f"[cyan]Extracting structured data from '{doc.source_name}'...[/cyan]"):
            result = extract_structured_data(
                document=doc,
                provider=provider,
                fields=parsed_fields,
                custom_schema=custom_schema,
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
            )

        formatted = format_extraction_text(result, fmt)
        _deliver_output(formatted, fmt, output, force, title="Extracted Data")
    except SmartCLIError as err:
        print_error(err)
        raise typer.Exit(code=err.exit_code) from err


@app.command()
def ask(
    file_path: Path = typer.Argument(..., help="Path to the document (.pdf, .docx, .txt, .md, .csv)."),
    question: str = typer.Argument(..., help="Question to ask about the document."),
    fmt: OutputFormat = typer.Option(
        OutputFormat.MARKDOWN,
        "--format",
        help="Output format: markdown, json, or text.",
    ),
    output: Optional[Path] = typer.Option(
        None,
        "--output",
        "-o",
        help="Write the answer to a file.",
    ),
    force: bool = typer.Option(
        False,
        "--force",
        "-f",
        help="Overwrite the output file if it already exists.",
    ),
) -> None:
    """Ask a context-aware question grounded in the supplied document."""
    try:
        if not question.strip():
            raise ValidationError("Question cannot be empty.")
        if output is not None:
            validate_output_path(output, overwrite=force)

        settings = load_settings()
        doc = load_document(file_path)
        provider = get_llm_provider(settings)

        with error_console.status(f"[cyan]Searching '{doc.source_name}' and generating answer...[/cyan]"):
            result = answer_question(
                document=doc,
                question=question,
                provider=provider,
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
            )

        formatted = format_qa_text(result, fmt)
        _deliver_output(formatted, fmt, output, force, title="Document Q&A")
    except SmartCLIError as err:
        print_error(err)
        raise typer.Exit(code=err.exit_code) from err


@app.command()
def analyze(
    file_path: Path = typer.Argument(..., help="Path to the document (.pdf, .docx, .txt, .md, .csv)."),
    fmt: OutputFormat = typer.Option(
        OutputFormat.MARKDOWN,
        "--format",
        help="Output format: markdown or json.",
    ),
    output: Optional[Path] = typer.Option(
        None,
        "--output",
        "-o",
        help="Write the analysis report to a file.",
    ),
    force: bool = typer.Option(
        False,
        "--force",
        "-f",
        help="Overwrite the output file if it already exists.",
    ),
) -> None:
    """Run a full analysis (executive summary + structured extraction) on a document."""
    try:
        if output is not None:
            validate_output_path(output, overwrite=force)

        settings = load_settings()
        doc = load_document(file_path)
        provider = get_llm_provider(settings)

        with error_console.status(f"[cyan]Analyzing '{doc.source_name}'...[/cyan]"):
            result = analyze_document(
                document=doc,
                provider=provider,
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
            )

        formatted = format_analysis_text(result, fmt)
        _deliver_output(formatted, fmt, output, force, title="Document Analysis")
    except SmartCLIError as err:
        print_error(err)
        raise typer.Exit(code=err.exit_code) from err


@app.command()
def text(
    content: str = typer.Argument(..., help="Inline text to process."),
    mode: SummaryMode = typer.Option(
        SummaryMode.SIMPLE,
        "--mode",
        "-m",
        help="Summarization mode when summarizing: simple, detailed, or executive.",
    ),
    length: SummaryLength = typer.Option(
        SummaryLength.MEDIUM,
        "--length",
        "-l",
        help="Target summary length: short, medium, or long.",
    ),
    extract_json: bool = typer.Option(
        False,
        "--extract",
        "-e",
        help="Extract structured JSON instead of summarizing.",
    ),
    fields: Optional[str] = typer.Option(
        None,
        "--fields",
        help="Comma-separated fields to extract (implies --extract).",
    ),
    fmt: Optional[OutputFormat] = typer.Option(
        None,
        "--format",
        help="Output format: markdown, json, or text.",
    ),
    output: Optional[Path] = typer.Option(
        None,
        "--output",
        "-o",
        help="Write the result to a file.",
    ),
    force: bool = typer.Option(
        False,
        "--force",
        "-f",
        help="Overwrite the output file if it already exists.",
    ),
) -> None:
    """Process inline text directly (summarize, simplify, or extract structured JSON)."""
    try:
        if output is not None:
            validate_output_path(output, overwrite=force)

        do_extract = extract_json or (fields is not None)
        resolved_fmt = fmt or (OutputFormat.JSON if do_extract else OutputFormat.MARKDOWN)
        parsed_fields = parse_fields_list(fields) if fields else None

        settings = load_settings()
        doc = load_raw_text(content)
        provider = get_llm_provider(settings)

        if do_extract:
            with error_console.status("[cyan]Extracting structured data from text...[/cyan]"):
                res = extract_structured_data(
                    document=doc,
                    provider=provider,
                    fields=parsed_fields,
                    chunk_size=settings.chunk_size,
                    chunk_overlap=settings.chunk_overlap,
                )
            formatted = format_extraction_text(res, resolved_fmt)
            _deliver_output(formatted, resolved_fmt, output, force, title="Extracted Data")
        else:
            with error_console.status(f"[cyan]Processing text ({mode.value})...[/cyan]"):
                res = summarize_document(
                    document=doc,
                    provider=provider,
                    mode=mode,
                    length=length,
                    chunk_size=settings.chunk_size,
                    chunk_overlap=settings.chunk_overlap,
                )
            formatted = format_summary_text(res, resolved_fmt)
            _deliver_output(formatted, resolved_fmt, output, force, title=f"Text Summary ({mode.value})")
    except SmartCLIError as err:
        print_error(err)
        raise typer.Exit(code=err.exit_code) from err


@app.command()
def web(
    port: int = typer.Option(
        8000,
        "--port",
        "-p",
        min=1024,
        max=65535,
        help="Local port to bind the web server on (127.0.0.1).",
    ),
    no_browser: bool = typer.Option(
        False,
        "--no-browser",
        help="Do not automatically open the default web browser.",
    ),
) -> None:
    """Launch the Smart AI Assistant local web application."""
    import threading
    import webbrowser

    import uvicorn

    from smartcli.web.app import create_app

    host = "127.0.0.1"
    url = f"http://{host}:{port}"
    console.print(f"[bold cyan]Starting Smart AI Assistant Web App at[/bold cyan] [underline]{url}[/underline]")
    console.print("[dim]Press Ctrl+C to stop the server.[/dim]")

    if not no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()

    try:
        uvicorn.run(create_app(), host=host, port=port, log_level="info")
    except KeyboardInterrupt:
        console.print("\n[bold cyan]Web server stopped.[/bold cyan]")
