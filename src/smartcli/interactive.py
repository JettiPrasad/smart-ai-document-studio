"""Interactive Rich terminal dashboard for Smart AI Assistant."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

from smartcli.ai.client import get_llm_provider
from smartcli.config import PLACEHOLDER_KEYS, Settings, load_settings
from smartcli.core.document_analyzer import analyze_document
from smartcli.core.extractor import extract_structured_data
from smartcli.core.question_answering import answer_question
from smartcli.core.summarizer import summarize_document
from smartcli.document.loader import load_document
from smartcli.models.schemas import (
    DocumentContent,
    OutputFormat,
    SummaryLength,
    SummaryMode,
)
from smartcli.utils.errors import SmartCLIError
from smartcli.utils.output import (
    console,
    format_analysis_text,
    format_extraction_text,
    format_qa_text,
    format_summary_text,
    print_error,
    write_output_file,
)
from smartcli.utils.validators import load_custom_schema, parse_fields_list


def _format_bytes(num_bytes: int | None) -> str:
    if num_bytes is None:
        return "N/A"
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def _dict_to_csv(data: dict[str, Any]) -> str:
    """Flatten a structured extraction dictionary into CSV rows."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Field", "Value"])
    for key, val in data.items():
        if isinstance(val, dict):
            for sub_k, sub_v in val.items():
                joined = ", ".join(str(x) for x in sub_v) if isinstance(sub_v, list) else str(sub_v or "")
                writer.writerow([f"{key}.{sub_k}", joined])
        elif isinstance(val, list):
            writer.writerow([key, "; ".join(str(x) for x in val)])
        else:
            writer.writerow([key, "" if val is None else str(val)])
    return buf.getvalue()


@dataclass
class InteractiveSession:
    """Persistent application session state across the entire interactive run."""

    settings: Settings
    document: DocumentContent | None = None
    file_size_bytes: int | None = None
    summaries: dict[str, str] = field(default_factory=dict)
    extracted_data: dict[str, Any] | None = None
    qa_history: list[dict[str, Any]] = field(default_factory=list)
    generated_results: list[dict[str, Any]] = field(default_factory=list)
    last_result_markdown: str | None = None
    last_result_text: str | None = None
    last_result_json: dict[str, Any] | None = None
    last_result_title: str | None = None
    history: list[dict[str, str]] = field(default_factory=list)

    def provider_display_name(self) -> str:
        base = (self.settings.llm_base_url or "").lower()
        if "generativelanguage.googleapis.com" in base or self.settings.llm_provider in {"google", "gemini"}:
            return "Google Gemini"
        return self.settings.llm_provider.upper()

    def is_api_configured(self) -> bool:
        key = self.settings.llm_api_key.strip().lower()
        return bool(key and key not in PLACEHOLDER_KEYS)

    def set_document(self, doc: DocumentContent, size_bytes: int) -> None:
        """Switch the active document while preserving session history."""
        self.document = doc
        self.file_size_bytes = size_bytes
        self.summaries = {}
        self.extracted_data = None
        self.qa_history = []

    def record_result(
        self,
        op_type: str,
        title: str,
        markdown_text: str,
        plain_text: str | None = None,
        json_data: dict[str, Any] | None = None,
    ) -> None:
        self.last_result_title = title
        self.last_result_markdown = markdown_text
        self.last_result_text = plain_text or markdown_text
        self.last_result_json = json_data
        timestamp = datetime.now().strftime("%H:%M:%S")
        doc_name = self.document.source_name if self.document else "N/A"
        self.generated_results.append(
            {
                "operation": op_type,
                "document": doc_name,
                "title": title,
                "time": timestamp,
            }
        )
        self.history.append(
            {
                "operation": op_type,
                "document": doc_name,
                "time": timestamp,
            }
        )


def render_welcome_screen(session: InteractiveSession) -> None:
    """Render the full welcome banner and initial session info ONCE at startup."""
    header_text = Text()
    header_text.append("SMART AI ASSISTANT\n", style="bold cyan")
    header_text.append("YOUR INTELLIGENT DOCUMENT COMPANION\n\n", style="bold white")
    header_text.append("Powered by Google Gemini AI.", style="dim")

    console.print(Panel(header_text, border_style="bright_cyan", expand=True))

    status_label = (
        "[bold green]Ready[/bold green]"
        if session.is_api_configured()
        else "[bold yellow]API key not configured[/bold yellow]"
    )
    session_table = Table(show_header=False, box=None, padding=(0, 2))
    session_table.add_column("Key", style="bold cyan", no_wrap=True)
    session_table.add_column("Value")
    session_table.add_row("Current document:", "No document loaded")
    session_table.add_row("AI provider:", f"{session.provider_display_name()} ({session.settings.llm_model})")
    session_table.add_row("System status:", status_label)

    console.print(Panel(session_table, title="CURRENT SESSION", border_style="blue", expand=True))


def render_main_menu(session: InteractiveSession) -> None:
    """Render compact active-session status and the main menu (without repeating welcome banner)."""
    doc_label = (
        f"[bold green]{session.document.source_name}[/bold green] "
        f"({session.document.file_type.upper()}, {session.document.word_count} words)"
        if session.document
        else "[dim]No document loaded[/dim]"
    )
    console.print(f"\n[bold cyan]Active Document:[/bold cyan] {doc_label}")

    menu_table = Table(show_header=False, box=None, padding=(0, 2))
    menu_table.add_column("Option", style="bold yellow", width=4, justify="right")
    menu_table.add_column("Action")
    options = [
        ("1.", "Upload / Change Document"),
        ("2.", "Generate Quick Summary"),
        ("3.", "Generate Detailed Summary"),
        ("4.", "Generate Executive Summary"),
        ("5.", "Extract Structured Data (JSON)"),
        ("6.", "Ask Questions About Document"),
        ("7.", "Complete Document Analysis"),
        ("8.", "View Document Information"),
        ("9.", "Export / Download Results"),
        ("10.", "Settings & Help"),
        ("0.", "Exit Application"),
    ]
    for num, label in options:
        menu_table.add_row(num, label)

    console.print(Panel(menu_table, title="MAIN MENU", border_style="green", expand=True))


def render_next_action_menu(session: InteractiveSession) -> None:
    """Render the compact document-focused next-action menu."""
    assert session.document is not None
    menu_table = Table(show_header=False, box=None, padding=(0, 2))
    menu_table.add_column("Option", style="bold yellow", width=4, justify="right")
    menu_table.add_column("Action")
    options = [
        ("1.", "Generate Quick Summary"),
        ("2.", "Generate Detailed Summary"),
        ("3.", "Generate Executive Summary"),
        ("4.", "Extract Structured Data"),
        ("5.", "Ask Questions About Document"),
        ("6.", "Complete Document Analysis"),
        ("7.", "View Document Information"),
        ("8.", "Back to Main Menu"),
        ("0.", "Exit"),
    ]
    for num, label in options:
        menu_table.add_row(num, label)

    console.print(
        Panel(
            menu_table,
            title=f"WHAT WOULD YOU LIKE TO DO NEXT? ({session.document.source_name})",
            border_style="cyan",
            expand=True,
        )
    )


def _offer_export(session: InteractiveSession) -> None:
    """Offer to save the most recent result right after an operation."""
    if session.last_result_markdown is None and session.last_result_json is None:
        return
    if Confirm.ask("\nWould you like to export/save this result?", default=False):
        _handle_export(session)


def _handle_upload(session: InteractiveSession) -> bool:
    """Prompt for and load a document into the persistent session. Returns True on success."""
    raw_path = Prompt.ask("Enter document path (.pdf, .docx, .txt, .md, .csv)").strip().strip('"').strip("'")
    if not raw_path:
        console.print("[yellow]Upload cancelled.[/yellow]")
        return False

    with console.status("[cyan]Loading and validating document...[/cyan]"):
        doc = load_document(raw_path)
        size_bytes = Path(raw_path).resolve().stat().st_size

    session.set_document(doc, size_bytes)

    info = Table(show_header=False, box=None)
    info.add_column("Field", style="bold cyan")
    info.add_column("Value")
    info.add_row("Filename:", doc.source_name)
    info.add_row("File type:", doc.file_type.upper())
    info.add_row("Word count:", str(doc.word_count))
    info.add_row("Pages / Sections:", str(doc.page_count))
    info.add_row("File size:", _format_bytes(size_bytes))

    console.print(Panel(info, title="DOCUMENT LOADED SUCCESSFULLY", border_style="green"))
    return True


def _ensure_document(session: InteractiveSession) -> bool:
    """Ensure an active document is loaded; offer to upload one if missing."""
    if session.document is not None:
        return True
    console.print(
        Panel(
            "[yellow]No document is currently loaded in this session.[/yellow]",
            title="Document Required",
            border_style="yellow",
        )
    )
    if Confirm.ask("Would you like to upload/load a document now?", default=True):
        return _handle_upload(session)
    return False


def _handle_summary(session: InteractiveSession, mode: SummaryMode) -> None:
    if not _ensure_document(session):
        return
    assert session.document is not None

    provider = get_llm_provider(session.settings)
    with console.status(f"[cyan]Generating {mode.value} summary...[/cyan]"):
        result = summarize_document(
            document=session.document,
            provider=provider,
            mode=mode,
            length=SummaryLength.MEDIUM,
            chunk_size=session.settings.chunk_size,
            chunk_overlap=session.settings.chunk_overlap,
        )

    session.summaries[mode.value] = result.summary
    md_text = format_summary_text(result, OutputFormat.MARKDOWN)
    plain_text = format_summary_text(result, OutputFormat.TEXT)
    session.record_result(
        op_type=f"{mode.value.title()} Summary",
        title=f"{mode.value.title()} Summary — {session.document.source_name}",
        markdown_text=md_text,
        plain_text=plain_text,
        json_data=result.model_dump(mode="json"),
    )
    console.print(Panel(Markdown(md_text), title=f"{mode.value.title()} Summary", border_style="cyan"))
    _offer_export(session)


def _handle_extract(session: InteractiveSession) -> None:
    if not _ensure_document(session):
        return
    assert session.document is not None

    console.print("\n[bold]Extraction Mode:[/bold]")
    console.print("  1. Predefined extraction fields")
    console.print("  2. Custom comma-separated fields")
    console.print("  3. Custom JSON schema file")
    choice = Prompt.ask("Choose extraction mode", choices=["1", "2", "3"], default="1")

    fields: list[str] | None = None
    custom_schema: dict[str, Any] | None = None

    if choice == "2":
        raw_fields = Prompt.ask('Enter comma-separated fields (e.g. "company, date, revenue, risks")')
        fields = parse_fields_list(raw_fields)
    elif choice == "3":
        schema_path = Prompt.ask("Enter path to JSON schema file").strip().strip('"').strip("'")
        custom_schema = load_custom_schema(schema_path)

    provider = get_llm_provider(session.settings)
    with console.status("[cyan]Extracting structured JSON data...[/cyan]"):
        result = extract_structured_data(
            document=session.document,
            provider=provider,
            fields=fields,
            custom_schema=custom_schema,
            chunk_size=session.settings.chunk_size,
            chunk_overlap=session.settings.chunk_overlap,
        )

    session.extracted_data = result.data
    pretty_json = json.dumps(result.data, indent=2, ensure_ascii=False)
    md_text = format_extraction_text(result, OutputFormat.MARKDOWN)
    session.record_result(
        op_type="Structured Extraction",
        title=f"Extracted Data — {session.document.source_name}",
        markdown_text=md_text,
        plain_text=pretty_json,
        json_data=result.data,
    )
    console.print(Panel(pretty_json, title="Extracted JSON", border_style="cyan"))
    _offer_export(session)


def _handle_qa(session: InteractiveSession) -> None:
    if not _ensure_document(session):
        return
    assert session.document is not None

    provider = get_llm_provider(session.settings)
    console.print(
        f"\n[bold cyan]Document Q&A ({session.document.source_name})[/bold cyan] "
        "[dim](Press Enter on an empty line or type 'back' to return)[/dim]"
    )

    while True:
        question = Prompt.ask("\n[bold yellow]Ask a question[/bold yellow]").strip()
        if not question or question.lower() in {"back", "exit", "quit"}:
            break

        try:
            with console.status("[cyan]Searching document and generating grounded answer...[/cyan]"):
                result = answer_question(
                    document=session.document,
                    question=question,
                    provider=provider,
                    chunk_size=session.settings.chunk_size,
                    chunk_overlap=session.settings.chunk_overlap,
                )
            session.qa_history.append(
                {
                    "question": result.question,
                    "answer": result.answer,
                    "citations": result.citations,
                }
            )
            md_text = format_qa_text(result, OutputFormat.MARKDOWN)
            plain_text = format_qa_text(result, OutputFormat.TEXT)
            session.record_result(
                op_type="Document Q&A",
                title=f"Q&A — {session.document.source_name}",
                markdown_text=md_text,
                plain_text=plain_text,
                json_data=result.model_dump(mode="json"),
            )
            console.print(Panel(Markdown(md_text), title="Answer", border_style="cyan"))
        except SmartCLIError as err:
            print_error(err)


def _handle_analyze(session: InteractiveSession) -> None:
    if not _ensure_document(session):
        return
    assert session.document is not None

    provider = get_llm_provider(session.settings)
    with console.status(f"[cyan]Running complete analysis on '{session.document.source_name}'...[/cyan]"):
        result = analyze_document(
            document=session.document,
            provider=provider,
            chunk_size=session.settings.chunk_size,
            chunk_overlap=session.settings.chunk_overlap,
        )

    session.summaries["executive"] = result.executive_summary
    session.extracted_data = result.extracted_data
    md_text = format_analysis_text(result, OutputFormat.MARKDOWN)
    session.record_result(
        op_type="Complete Analysis",
        title=f"Analysis — {session.document.source_name}",
        markdown_text=md_text,
        plain_text=md_text,
        json_data=result.model_dump(mode="json"),
    )
    console.print(Panel(Markdown(md_text), title="Complete Document Analysis", border_style="cyan"))
    _offer_export(session)


def _handle_doc_info(session: InteractiveSession) -> None:
    if not _ensure_document(session):
        return
    assert session.document is not None
    doc = session.document

    table = Table(title=f"Document Information: {doc.source_name}", border_style="blue")
    table.add_column("Property", style="bold cyan")
    table.add_column("Value")
    table.add_row("Filename", doc.source_name)
    table.add_row("File Type", doc.file_type.upper())
    table.add_row("File Size", _format_bytes(session.file_size_bytes))
    table.add_row("Pages / Sections", str(doc.page_count))
    table.add_row("Word Count", str(doc.word_count))
    table.add_row("Character Count", str(doc.char_count))
    sections = [p.section_title for p in doc.pages if p.section_title]
    table.add_row("Detected Sections", ", ".join(sections[:10]) if sections else "N/A")
    table.add_row("Supported Formats", ".pdf, .docx, .txt, .md, .csv")
    console.print(table)


def _handle_export(session: InteractiveSession) -> None:
    if session.last_result_markdown is None and session.last_result_json is None:
        console.print("[yellow]No generated results available to export yet. Run a summary, extraction, or analysis first.[/yellow]")
        return

    fmt_choice = Prompt.ask(
        "Export format",
        choices=["txt", "md", "json", "csv"],
        default="md",
    )

    if fmt_choice == "json":
        content = json.dumps(
            session.last_result_json if session.last_result_json is not None else {"result": session.last_result_text},
            indent=2,
            ensure_ascii=False,
        )
    elif fmt_choice == "csv":
        if session.last_result_json is not None:
            content = _dict_to_csv(session.last_result_json)
        else:
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(["Title", "Content"])
            writer.writerow([session.last_result_title or "Result", session.last_result_text or ""])
            content = buf.getvalue()
    elif fmt_choice == "txt":
        content = session.last_result_text or session.last_result_markdown or ""
    else:
        content = session.last_result_markdown or session.last_result_text or ""

    default_name = f"output/smartcli_export.{fmt_choice}"
    out_path = Prompt.ask("Output file path", default=default_name).strip()
    force = False
    if Path(out_path).exists():
        force = Confirm.ask(f"File '{out_path}' already exists. Overwrite?", default=False)
    saved = write_output_file(content, out_path, overwrite=force)
    console.print(f"[bold green]Exported successfully to:[/bold green] {saved}")


def _handle_settings_and_help(session: InteractiveSession) -> None:
    table = Table(title="Settings & Help", border_style="magenta")
    table.add_column("Setting", style="bold cyan")
    table.add_column("Current Value")
    table.add_row("AI Provider", session.provider_display_name())
    table.add_row("Model Name", session.settings.llm_model)
    table.add_row("Base URL", session.settings.llm_base_url or "(Default)")
    table.add_row(
        "API Key Status",
        "[green]Configured (hidden)[/green]" if session.is_api_configured() else "[red]Missing — set LLM_API_KEY in .env[/red]",
    )
    table.add_row("Chunk Size / Overlap", f"{session.settings.chunk_size} / {session.settings.chunk_overlap}")
    table.add_row("Supported Formats", ".pdf, .docx, .txt, .md, .csv")
    console.print(table)

    console.print(
        Panel(
            "• Direct CLI commands remain available: [cyan]smartcli summarize[/cyan], "
            "[cyan]extract[/cyan], [cyan]ask[/cyan], [cyan]analyze[/cyan], [cyan]text[/cyan]\n"
            "• Start the local web dashboard anytime with: [cyan]smartcli web[/cyan]\n"
            "• API keys are read securely from [cyan].env[/cyan] and never displayed.",
            title="Help",
            border_style="blue",
        )
    )

    if Confirm.ask("Change model or chunk size for this session?", default=False):
        new_model = Prompt.ask("Model name", default=session.settings.llm_model).strip()
        new_chunk_raw = Prompt.ask("Chunk size", default=str(session.settings.chunk_size)).strip()
        try:
            new_chunk = max(500, int(new_chunk_raw))
        except ValueError:
            console.print("[yellow]Invalid chunk size; keeping previous value.[/yellow]")
            new_chunk = session.settings.chunk_size

        session.settings = Settings(
            llm_provider=session.settings.llm_provider,
            llm_api_key=session.settings.llm_api_key,
            llm_model=new_model or session.settings.llm_model,
            llm_base_url=session.settings.llm_base_url,
            chunk_size=new_chunk,
            chunk_overlap=min(session.settings.chunk_overlap, new_chunk - 1),
            request_timeout=session.settings.request_timeout,
            max_retries=session.settings.max_retries,
            max_upload_mb=session.settings.max_upload_mb,
        )
        console.print("[green]Session settings updated (in-memory only; .env unchanged).[/green]")


def _document_action_loop(session: InteractiveSession) -> bool:
    """Focused document workspace loop. Returns True to return to Main Menu, False to Exit."""
    while session.document is not None:
        try:
            render_next_action_menu(session)
            next_choice = Prompt.ask("Select an action [0-8]").strip()

            if next_choice == "0":
                return False
            elif next_choice == "8":
                return True
            elif next_choice == "1":
                _handle_summary(session, SummaryMode.SIMPLE)
            elif next_choice == "2":
                _handle_summary(session, SummaryMode.DETAILED)
            elif next_choice == "3":
                _handle_summary(session, SummaryMode.EXECUTIVE)
            elif next_choice == "4":
                _handle_extract(session)
            elif next_choice == "5":
                _handle_qa(session)
            elif next_choice == "6":
                _handle_analyze(session)
            elif next_choice == "7":
                _handle_doc_info(session)
            else:
                console.print("[bold red]Invalid option.[/bold red] Please enter a number between 0 and 8.")
        except SmartCLIError as err:
            print_error(err)
    return True


def run_interactive_dashboard() -> None:
    """Launch the interactive Smart AI Assistant terminal dashboard."""
    settings = load_settings()
    session = InteractiveSession(settings=settings)

    # Display welcome screen ONCE on startup
    render_welcome_screen(session)

    while True:
        try:
            render_main_menu(session)
            choice = Prompt.ask("Select an option [0-10]").strip()

            if choice == "0":
                console.print("[bold cyan]Goodbye![/bold cyan]")
                break
            elif choice == "1":
                if _handle_upload(session):
                    if not _document_action_loop(session):
                        console.print("[bold cyan]Goodbye![/bold cyan]")
                        break
            elif choice == "2":
                _handle_summary(session, SummaryMode.SIMPLE)
                if session.document and not _document_action_loop(session):
                    console.print("[bold cyan]Goodbye![/bold cyan]")
                    break
            elif choice == "3":
                _handle_summary(session, SummaryMode.DETAILED)
                if session.document and not _document_action_loop(session):
                    console.print("[bold cyan]Goodbye![/bold cyan]")
                    break
            elif choice == "4":
                _handle_summary(session, SummaryMode.EXECUTIVE)
                if session.document and not _document_action_loop(session):
                    console.print("[bold cyan]Goodbye![/bold cyan]")
                    break
            elif choice == "5":
                _handle_extract(session)
                if session.document and not _document_action_loop(session):
                    console.print("[bold cyan]Goodbye![/bold cyan]")
                    break
            elif choice == "6":
                _handle_qa(session)
                if session.document and not _document_action_loop(session):
                    console.print("[bold cyan]Goodbye![/bold cyan]")
                    break
            elif choice == "7":
                _handle_analyze(session)
                if session.document and not _document_action_loop(session):
                    console.print("[bold cyan]Goodbye![/bold cyan]")
                    break
            elif choice == "8":
                _handle_doc_info(session)
            elif choice == "9":
                _handle_export(session)
            elif choice == "10":
                _handle_settings_and_help(session)
            else:
                console.print("[bold red]Invalid option.[/bold red] Please enter a number between 0 and 10.")
        except SmartCLIError as err:
            print_error(err)
        except (KeyboardInterrupt, EOFError):
            console.print("\n[bold cyan]Session interrupted. Exiting Smart AI Assistant.[/bold cyan]")
            break
