"""Input, path, and schema validators for Smart Assistant CLI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from smartcli.utils.errors import DocumentError, ValidationError

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv"}


def validate_input_file(file_path: str | Path, base_dir: Path | None = None) -> Path:
    """Validate that an input document path exists, is a regular file, and has a supported extension."""
    raw = Path(file_path)
    resolved = raw.resolve()

    if base_dir is not None:
        resolved_base = base_dir.resolve()
        try:
            resolved.relative_to(resolved_base)
        except ValueError as exc:
            raise ValidationError(
                f"Access denied: path '{file_path}' escapes the allowed workspace directory."
            ) from exc

    if not resolved.exists():
        raise DocumentError(
            f"File not found: '{file_path}'.",
            hint="Check the file path and try again.",
        )
    if not resolved.is_file():
        raise DocumentError(f"Path '{file_path}' is a directory, not a file.")

    ext = resolved.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        supported_list = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise DocumentError(
            f"Unsupported file format '{ext or '<none>'}' for '{resolved.name}'.",
            hint=f"Supported formats are: {supported_list}.",
        )
    return resolved


def validate_output_path(output_path: str | Path, overwrite: bool = False) -> Path:
    """Validate an output file path and prevent accidental overwrites."""
    target = Path(output_path).resolve()

    if target.exists() and target.is_dir():
        raise ValidationError(f"Output path '{output_path}' is a directory. Provide a file path.")

    if target.exists() and not overwrite:
        raise ValidationError(
            f"Output file '{output_path}' already exists.",
            hint="Pass --force (or --overwrite) to replace the existing file, or choose a different path.",
        )

    return target


def parse_fields_list(fields_raw: str) -> list[str]:
    """Parse a comma-separated list of extraction field names."""
    fields = [part.strip() for part in fields_raw.split(",") if part.strip()]
    if not fields:
        raise ValidationError(
            "No valid field names provided in --fields.",
            hint='Provide a comma-separated list, e.g. --fields "company, date, revenue, risks".',
        )
    # Deduplicate while preserving order
    seen: set[str] = set()
    unique: list[str] = []
    for item in fields:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def load_custom_schema(schema_path: str | Path) -> dict[str, Any]:
    """Load and validate a user-supplied JSON schema file."""
    path = Path(schema_path).resolve()
    if not path.exists() or not path.is_file():
        raise ValidationError(f"Schema file not found: '{schema_path}'.")

    try:
        content = path.read_text(encoding="utf-8")
        parsed = json.loads(content)
    except (OSError, UnicodeDecodeError) as exc:
        raise ValidationError(f"Unable to read schema file '{schema_path}': {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid JSON in schema file '{schema_path}': {exc}") from exc

    if not isinstance(parsed, dict) or not parsed:
        raise ValidationError(
            "Custom schema must be a non-empty JSON object.",
            hint="Provide either a JSON Schema object (with 'properties') or a key-to-description mapping.",
        )
    return parsed
