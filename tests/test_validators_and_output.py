"""Tests for validators, path safety, and output file generation."""

from __future__ import annotations

from pathlib import Path

import pytest

from smartcli.utils.errors import ValidationError
from smartcli.utils.output import write_output_file
from smartcli.utils.validators import load_custom_schema, parse_fields_list, validate_input_file


def test_parse_fields_list_deduplicates() -> None:
    assert parse_fields_list("company, date, Company, risks") == ["company", "date", "risks"]
    with pytest.raises(ValidationError):
        parse_fields_list(" , , ")


def test_write_output_file_prevents_accidental_overwrite(tmp_path: Path) -> None:
    out_file = tmp_path / "nested" / "result.json"
    saved = write_output_file('{"ok": true}', out_file, overwrite=False)
    assert saved.exists()
    assert saved.read_text(encoding="utf-8") == '{"ok": true}'

    with pytest.raises(ValidationError, match="already exists"):
        write_output_file('{"ok": false}', out_file, overwrite=False)

    write_output_file('{"ok": false}', out_file, overwrite=True)
    assert out_file.read_text(encoding="utf-8") == '{"ok": false}'


def test_path_traversal_protection(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside.txt"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    with pytest.raises(ValidationError, match="Access denied"):
        validate_input_file(outside, base_dir=workspace)


def test_load_custom_schema_validation(tmp_path: Path) -> None:
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValidationError, match="Invalid JSON"):
        load_custom_schema(bad_json)
