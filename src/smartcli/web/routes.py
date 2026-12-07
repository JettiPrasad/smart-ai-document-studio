"""FastAPI routes for the Smart AI Assistant local web application."""

from __future__ import annotations

import csv
import io
import json
import logging
import re
import tempfile
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from smartcli.ai.client import get_llm_provider
from smartcli.config import PLACEHOLDER_KEYS, Settings
from smartcli.core.document_analyzer import analyze_document
from smartcli.core.extractor import extract_structured_data
from smartcli.core.question_answering import answer_question
from smartcli.core.summarizer import summarize_document
from smartcli.document.loader import load_document
from smartcli.models.schemas import OutputFormat, SummaryLength, SummaryMode
from smartcli.utils.errors import SmartCLIError
from smartcli.utils.output import (
    format_analysis_text,
    format_extraction_text,
    format_qa_text,
    format_summary_text,
)
from smartcli.utils.validators import SUPPORTED_EXTENSIONS, parse_fields_list
from smartcli.web.dependencies import get_app_settings, resolve_session
from smartcli.web.session import WebSession

router = APIRouter()
logger = logging.getLogger("smartcli.web.upload")


def _sanitize_filename(raw_name: str | None) -> str:
    base = Path(raw_name or "uploaded_file").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    return cleaned or "document"


def _provider_display_name(settings: Settings) -> str:
    base = (settings.llm_base_url or "").lower()
    if "generativelanguage.googleapis.com" in base or settings.llm_provider in {"google", "gemini"}:
        return "Google Gemini"
    return settings.llm_provider.upper()


def _is_ai_configured(settings: Settings) -> bool:
    key = settings.llm_api_key.strip().lower()
    return bool(key and key not in PLACEHOLDER_KEYS)


def _require_document(session: WebSession):
    if session.document is None:
        raise HTTPException(
            status_code=400,
            detail="No document is loaded in your session. Upload a document first.",
        )
    return session.document


def _handle_smartcli_error(err: SmartCLIError) -> HTTPException:
    status = 400
    if err.exit_code == 2:
        status = 503  # Missing/invalid API config
    elif err.exit_code == 5:
        status = 502  # Upstream AI provider error
    detail = f"{err.message} {err.hint}".strip() if err.hint else err.message
    return HTTPException(status_code=status, detail=detail)


class SummarizeRequest(BaseModel):
    mode: SummaryMode = SummaryMode.SIMPLE
    length: SummaryLength = SummaryLength.MEDIUM


class ExtractRequest(BaseModel):
    mode: str = Field(default="predefined", pattern="^(predefined|fields|schema)$")
    fields: str | None = None
    schema_json: dict[str, Any] | None = None


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)


class ExportRequest(BaseModel):
    format: str = Field(default="md", pattern="^(txt|md|json|csv)$")
    title: str = "smartcli_result"
    content_markdown: str = ""
    content_text: str = ""
    content_json: dict[str, Any] | None = None


@router.get("/", response_class=HTMLResponse)
def index_page(
    request: Request,
    response: Response,
    session: WebSession = Depends(resolve_session),
    settings: Settings = Depends(get_app_settings),
) -> HTMLResponse:
    templates = request.app.state.templates
    html_resp = templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "ai_configured": _is_ai_configured(settings),
            "provider_name": _provider_display_name(settings),
            "model_name": settings.llm_model,
            "max_upload_mb": settings.max_upload_mb,
        },
    )
    # Propagate session cookie set on `response` if a new session was created
    for header_val in response.headers.getlist("set-cookie"):
        html_resp.headers.append("set-cookie", header_val)
    return html_resp


@router.get("/health")
def health_check(settings: Settings = Depends(get_app_settings)) -> dict[str, Any]:
    return {
        "status": "ok",
        "provider": _provider_display_name(settings),
        "model": settings.llm_model,
        "ai_configured": _is_ai_configured(settings),
        "max_upload_mb": settings.max_upload_mb,
    }


@router.get("/api/document")
def get_document_status(session: WebSession = Depends(resolve_session)) -> dict[str, Any]:
    if session.document is None:
        return {"loaded": False}
    doc = session.document
    sections = [p.section_title for p in doc.pages if p.section_title]
    return {
        "loaded": True,
        "filename": doc.source_name,
        "file_type": doc.file_type,
        "file_size": session.file_size_bytes,
        "page_count": doc.page_count,
        "word_count": doc.word_count,
        "char_count": doc.char_count,
        "sections": sections[:20],
        "uploaded_at": session.uploaded_at,
    }


@router.delete("/api/document")
def delete_document(session: WebSession = Depends(resolve_session)) -> dict[str, Any]:
    session.document = None
    session.file_size_bytes = None
    session.uploaded_at = None
    return {"loaded": False, "message": "Document removed from session."}


@router.post("/api/upload")
async def upload_document(
    file: UploadFile = File(...),
    session: WebSession = Depends(resolve_session),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    started_at = time.perf_counter()
    safe_name = _sanitize_filename(file.filename)
    logger.info("stage=UPLOAD_STARTED filename=%s", safe_name)

    try:
        raw_bytes = await file.read()
    finally:
        await file.close()

    logger.info(
        "stage=FILE_RECEIVED filename=%s bytes=%d elapsed_ms=%.1f",
        safe_name,
        len(raw_bytes),
        (time.perf_counter() - started_at) * 1000,
    )

    ext = Path(safe_name).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{ext or '<none>'}'. Allowed formats: {allowed}.",
        )

    max_bytes = settings.max_upload_mb * 1024 * 1024
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum upload limit of {settings.max_upload_mb} MB.",
        )

    logger.info(
        "stage=FILE_VALIDATED filename=%s ext=%s elapsed_ms=%.1f",
        safe_name,
        ext,
        (time.perf_counter() - started_at) * 1000,
    )

    # Store with randomized internal filename inside an ephemeral temp directory
    with tempfile.TemporaryDirectory(prefix="smartcli_upload_", ignore_cleanup_errors=True) as tmp_dir:
        internal_name = f"{uuid.uuid4().hex}{ext}"
        temp_path = Path(tmp_dir) / internal_name
        temp_path.write_bytes(raw_bytes)
        logger.info(
            "stage=FILE_SAVED filename=%s elapsed_ms=%.1f",
            safe_name,
            (time.perf_counter() - started_at) * 1000,
        )

        logger.info("stage=TEXT_EXTRACTION_STARTED filename=%s", safe_name)
        try:
            doc = await run_in_threadpool(load_document, temp_path)
        except SmartCLIError as err:
            logger.warning(
                "stage=TEXT_EXTRACTION_FAILED filename=%s error=%s elapsed_ms=%.1f",
                safe_name,
                err.message,
                (time.perf_counter() - started_at) * 1000,
            )
            raise _handle_smartcli_error(err) from err
        except Exception as exc:
            logger.exception("stage=TEXT_EXTRACTION_ERROR filename=%s", safe_name)
            raise HTTPException(
                status_code=500,
                detail=f"Failed to process uploaded file '{safe_name}'.",
            ) from exc

        logger.info(
            "stage=TEXT_EXTRACTION_COMPLETED filename=%s pages=%d words=%d elapsed_ms=%.1f",
            safe_name,
            doc.page_count,
            doc.word_count,
            (time.perf_counter() - started_at) * 1000,
        )

    # Preserve sanitized user-facing filename (never expose temp path)
    doc.source_name = safe_name
    session.document = doc
    session.file_size_bytes = len(raw_bytes)
    session.uploaded_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    session.add_history("Document Upload", safe_name)
    logger.info(
        "stage=SESSION_UPDATED filename=%s elapsed_ms=%.1f",
        safe_name,
        (time.perf_counter() - started_at) * 1000,
    )

    total_ms = (time.perf_counter() - started_at) * 1000
    logger.info("stage=UPLOAD_COMPLETED filename=%s elapsed_ms=%.1f", safe_name, total_ms)

    return {
        "loaded": True,
        "filename": doc.source_name,
        "file_type": doc.file_type,
        "file_size": session.file_size_bytes,
        "page_count": doc.page_count,
        "word_count": doc.word_count,
        "char_count": doc.char_count,
        "uploaded_at": session.uploaded_at,
    }


@router.post("/api/summarize")
def api_summarize(
    payload: SummarizeRequest,
    session: WebSession = Depends(resolve_session),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    doc = _require_document(session)
    try:
        provider = get_llm_provider(settings)
        result = summarize_document(
            document=doc,
            provider=provider,
            mode=payload.mode,
            length=payload.length,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
    except SmartCLIError as err:
        raise _handle_smartcli_error(err) from err

    session.add_history(f"{payload.mode.value.title()} Summary", doc.source_name)
    return {
        "operation": f"{payload.mode.value}_summary",
        "source": result.source,
        "mode": result.mode.value,
        "length": result.length.value,
        "summary": result.summary,
        "markdown": format_summary_text(result, OutputFormat.MARKDOWN),
        "plain_text": format_summary_text(result, OutputFormat.TEXT),
        "json_data": result.model_dump(mode="json"),
        "chunks_processed": result.chunks_processed,
    }


@router.post("/api/extract")
def api_extract(
    payload: ExtractRequest,
    session: WebSession = Depends(resolve_session),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    doc = _require_document(session)
    fields_list: list[str] | None = None
    custom_schema: dict[str, Any] | None = None

    try:
        if payload.mode == "fields":
            if not payload.fields or not payload.fields.strip():
                raise HTTPException(status_code=400, detail="Provide comma-separated fields for custom field extraction.")
            fields_list = parse_fields_list(payload.fields)
        elif payload.mode == "schema":
            if not payload.schema_json:
                raise HTTPException(status_code=400, detail="Provide a valid JSON schema object.")
            custom_schema = payload.schema_json

        provider = get_llm_provider(settings)
        result = extract_structured_data(
            document=doc,
            provider=provider,
            fields=fields_list,
            custom_schema=custom_schema,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
    except SmartCLIError as err:
        raise _handle_smartcli_error(err) from err

    session.add_history("Structured Extraction", doc.source_name)
    return {
        "operation": "extract",
        "source": result.source,
        "schema_type": result.schema_type,
        "data": result.data,
        "missing_fields": result.missing_fields,
        "markdown": format_extraction_text(result, OutputFormat.MARKDOWN),
        "json_data": result.data,
    }


@router.post("/api/ask")
def api_ask(
    payload: AskRequest,
    session: WebSession = Depends(resolve_session),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    doc = _require_document(session)
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question must not be empty.")

    try:
        provider = get_llm_provider(settings)
        result = answer_question(
            document=doc,
            question=question,
            provider=provider,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
    except SmartCLIError as err:
        raise _handle_smartcli_error(err) from err

    session.add_history("Document Q&A", doc.source_name)
    return {
        "operation": "ask",
        "source": result.source,
        "question": result.question,
        "answer": result.answer,
        "found_in_document": result.found_in_document,
        "citations": result.citations,
        "markdown": format_qa_text(result, OutputFormat.MARKDOWN),
        "plain_text": format_qa_text(result, OutputFormat.TEXT),
        "json_data": result.model_dump(mode="json"),
    }


@router.post("/api/analyze")
def api_analyze(
    session: WebSession = Depends(resolve_session),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    doc = _require_document(session)
    try:
        provider = get_llm_provider(settings)
        result = analyze_document(
            document=doc,
            provider=provider,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
    except SmartCLIError as err:
        raise _handle_smartcli_error(err) from err

    session.add_history("Complete Analysis", doc.source_name)
    return {
        "operation": "analyze",
        "source": result.source,
        "file_type": result.file_type,
        "page_count": result.page_count,
        "word_count": result.word_count,
        "executive_summary": result.executive_summary,
        "extracted_data": result.extracted_data,
        "markdown": format_analysis_text(result, OutputFormat.MARKDOWN),
        "json_data": result.model_dump(mode="json"),
    }


@router.get("/api/history")
def api_history(session: WebSession = Depends(resolve_session)) -> dict[str, Any]:
    return {
        "history": [
            {
                "id": item.id,
                "operation": item.operation,
                "document_name": item.document_name,
                "timestamp": item.timestamp,
                "available": item.available,
            }
            for item in session.history
        ]
    }


@router.post("/api/export")
def api_export(payload: ExportRequest) -> StreamingResponse:
    safe_stem = re.sub(r"[^A-Za-z0-9_-]", "_", payload.title).strip("_") or "smartcli_result"
    fmt = payload.format

    if fmt == "json":
        body = json.dumps(
            payload.content_json if payload.content_json is not None else {"result": payload.content_text},
            indent=2,
            ensure_ascii=False,
        )
        media_type = "application/json; charset=utf-8"
    elif fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        if payload.content_json:
            writer.writerow(["Field", "Value"])
            for k, v in payload.content_json.items():
                if isinstance(v, dict):
                    for sk, sv in v.items():
                        joined = ", ".join(str(x) for x in sv) if isinstance(sv, list) else str(sv or "")
                        writer.writerow([f"{k}.{sk}", joined])
                elif isinstance(v, list):
                    writer.writerow([k, "; ".join(str(x) for x in v)])
                else:
                    writer.writerow([k, "" if v is None else str(v)])
        else:
            writer.writerow(["Title", "Content"])
            writer.writerow([safe_stem, payload.content_text or payload.content_markdown])
        body = buf.getvalue()
        media_type = "text/csv; charset=utf-8"
    elif fmt == "txt":
        body = payload.content_text or payload.content_markdown
        media_type = "text/plain; charset=utf-8"
    else:
        body = payload.content_markdown or payload.content_text
        media_type = "text/markdown; charset=utf-8"

    filename = f"{safe_stem}.{fmt}"
    return StreamingResponse(
        iter([body.encode("utf-8")]),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
