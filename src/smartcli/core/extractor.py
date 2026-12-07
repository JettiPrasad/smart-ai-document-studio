"""Structured data extraction with Pydantic and custom schema validation."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError as PydanticValidationError

from smartcli.ai.prompts import (
    build_custom_fields_extraction_prompts,
    build_custom_schema_extraction_prompts,
    build_predefined_extraction_prompts,
)
from smartcli.ai.provider import LLMProvider
from smartcli.document.chunker import chunk_document
from smartcli.models.schemas import DocumentContent, ExtractionResult, PredefinedExtraction
from smartcli.utils.errors import AIProviderError


def _merge_values(existing: Any, incoming: Any) -> Any:
    """Merge two extracted field values across document chunks without inventing data."""
    if existing is None:
        return incoming
    if incoming is None:
        return existing

    if isinstance(existing, list) and isinstance(incoming, list):
        merged = list(existing)
        seen = {repr(item).lower() for item in merged}
        for item in incoming:
            key = repr(item).lower()
            if key not in seen:
                seen.add(key)
                merged.append(item)
        return merged

    if isinstance(existing, dict) and isinstance(incoming, dict):
        merged_dict = dict(existing)
        for k, v in incoming.items():
            merged_dict[k] = _merge_values(merged_dict.get(k), v)
        return merged_dict

    # For scalars, keep the first non-empty value
    if isinstance(existing, str) and not existing.strip():
        return incoming
    return existing


def _merge_chunk_dicts(chunk_results: list[dict[str, Any]]) -> dict[str, Any]:
    """Merge multiple chunk extraction dictionaries into one unified dictionary."""
    merged: dict[str, Any] = {}
    for result in chunk_results:
        for key, value in result.items():
            merged[key] = _merge_values(merged.get(key), value)
    return merged


def _find_missing_fields(data: dict[str, Any], expected_keys: list[str] | None = None) -> list[str]:
    """Identify fields that are null or empty."""
    keys = expected_keys if expected_keys is not None else list(data.keys())
    missing: list[str] = []
    for key in keys:
        val = data.get(key)
        if val is None or val == "" or val == []:
            missing.append(key)
    return missing


def extract_structured_data(
    document: DocumentContent,
    provider: LLMProvider,
    fields: list[str] | None = None,
    custom_schema: dict[str, Any] | None = None,
    chunk_size: int = 6000,
    chunk_overlap: int = 400,
) -> ExtractionResult:
    """Extract structured JSON from a document using predefined, custom fields, or custom schema."""
    chunks = chunk_document(document, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    if not chunks:
        raise ValueError("Document produced no text chunks for extraction.")

    chunk_outputs: list[dict[str, Any]] = []
    for chunk in chunks:
        if custom_schema is not None:
            sys_p, usr_p = build_custom_schema_extraction_prompts(
                chunk.text, custom_schema, location_label=chunk.location_label
            )
            schema_type = "custom_schema"
        elif fields is not None:
            sys_p, usr_p = build_custom_fields_extraction_prompts(
                chunk.text, fields, location_label=chunk.location_label
            )
            schema_type = "custom_fields"
        else:
            sys_p, usr_p = build_predefined_extraction_prompts(
                chunk.text, location_label=chunk.location_label
            )
            schema_type = "predefined"

        raw_dict = provider.complete_json(sys_p, usr_p)
        chunk_outputs.append(raw_dict)

    merged = _merge_chunk_dicts(chunk_outputs)

    if schema_type == "predefined":
        try:
            validated = PredefinedExtraction.model_validate(merged)
        except PydanticValidationError as exc:
            raise AIProviderError(
                f"Extracted JSON failed predefined schema validation: {exc}"
            ) from exc
        final_data = validated.model_dump(mode="json")
        missing = _find_missing_fields(final_data)
    elif schema_type == "custom_fields" and fields is not None:
        final_data = {field: merged.get(field, None) for field in fields}
        missing = _find_missing_fields(final_data, fields)
    else:
        # Custom schema: ensure top-level properties from JSON schema exist if defined
        expected_props: list[str] = []
        if custom_schema and isinstance(custom_schema.get("properties"), dict):
            expected_props = list(custom_schema["properties"].keys())
        elif custom_schema:
            expected_props = [k for k in custom_schema.keys() if k not in {"$schema", "title", "type", "description", "required"}]

        final_data = dict(merged)
        for prop in expected_props:
            final_data.setdefault(prop, None)
        missing = _find_missing_fields(final_data, expected_props or None)

    return ExtractionResult(
        source=document.source_name,
        schema_type=schema_type,
        data=final_data,
        missing_fields=missing,
        chunks_processed=len(chunks),
        model_used=provider.model_name,
    )
