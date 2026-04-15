"""End-to-end CLI tests."""

from __future__ import annotations

import json
import sys
from io import BytesIO, StringIO
from pathlib import Path

import pytest

from csv_profile.cli import EXIT_ARGS, EXIT_IO, EXIT_OK, main


def _run(argv, capsys):
    rc = main(argv)
    captured = capsys.readouterr()
    return rc, captured.out, captured.err


def test_cli_mixed_csv_human(mixed_csv: Path, capsys):
    rc, out, _ = _run([str(mixed_csv)], capsys)
    assert rc == EXIT_OK
    assert "rows=4" in out
    assert "cols=5" in out
    # Schema inference sanity: id=int, name=string, age=int, active=bool, signup=date
    assert "id" in out and "int" in out
    assert "signup" in out and "date" in out


def test_cli_json_output_parses(mixed_csv: Path, capsys):
    rc, out, _ = _run([str(mixed_csv), "--format", "json"], capsys)
    assert rc == EXIT_OK
    data = json.loads(out)
    assert data["row_count"] == 4
    assert data["column_count"] == 5
    name_to_type = {c["name"]: c["type"] for c in data["columns"]}
    assert name_to_type["id"] == "int"
    assert name_to_type["name"] == "string"
    assert name_to_type["age"] == "int"
    assert name_to_type["active"] == "bool"
    assert name_to_type["signup"] == "date"
    # Null counts: age has one null, signup has one null.
    name_to_nulls = {c["name"]: c["null_count"] for c in data["columns"]}
    assert name_to_nulls["age"] == 1
    assert name_to_nulls["signup"] == 1


def test_cli_markdown_format(mixed_csv: Path, capsys):
    rc, out, _ = _run([str(mixed_csv), "--format", "markdown"], capsys)
    assert rc == EXIT_OK
    assert "| Column | Type |" in out


def test_cli_missing_file(tmp_path: Path, capsys):
    rc, _, err = _run([str(tmp_path / "nope.csv")], capsys)
    assert rc == EXIT_IO
    assert "file not found" in err


def test_cli_delimiter_override(tab_csv: Path, capsys):
    rc, out, _ = _run([str(tab_csv), "--delimiter", "\t", "--format", "json"], capsys)
    assert rc == EXIT_OK
    data = json.loads(out)
    assert data["delimiter"] == "\t"
    assert data["column_count"] == 3


def test_cli_auto_sniff_tab(tab_csv: Path, capsys):
    rc, out, _ = _run([str(tab_csv), "--format", "json"], capsys)
    assert rc == EXIT_OK
    data = json.loads(out)
    assert data["delimiter"] == "\t"


def test_cli_bom_file(bom_csv: Path, capsys):
    rc, out, _ = _run([str(bom_csv), "--format", "json"], capsys)
    assert rc == EXIT_OK
    data = json.loads(out)
    assert data["encoding"] == "utf-8-sig"
    # The first header must be 'id', not '\ufeffid'.
    assert data["columns"][0]["name"] == "id"


def test_cli_latin1_fallback(latin1_csv: Path, capsys):
    rc, out, _ = _run([str(latin1_csv), "--format", "json"], capsys)
    assert rc == EXIT_OK
    data = json.loads(out)
    assert data["encoding"] == "latin-1"


def test_cli_columns_filter(mixed_csv: Path, capsys):
    rc, out, _ = _run(
        [str(mixed_csv), "--columns", "id,name", "--format", "json"], capsys
    )
    assert rc == EXIT_OK
    data = json.loads(out)
    assert data["column_count"] == 2
    assert [c["name"] for c in data["columns"]] == ["id", "name"]


def test_cli_sample_limits_rows(mixed_csv: Path, capsys):
    rc, out, _ = _run(
        [str(mixed_csv), "--sample", "2", "--format", "json"], capsys
    )
    assert rc == EXIT_OK
    data = json.loads(out)
    assert data["row_count"] == 2


def test_cli_bad_sample(mixed_csv: Path, capsys):
    rc, _, err = _run([str(mixed_csv), "--sample", "0"], capsys)
    assert rc == EXIT_ARGS
    assert "positive" in err


def test_cli_bad_columns(mixed_csv: Path, capsys):
    rc, _, err = _run([str(mixed_csv), "--columns", ""], capsys)
    assert rc == EXIT_ARGS


def test_cli_stdin(mixed_csv: Path, capsys, monkeypatch):
    raw = mixed_csv.read_bytes()

    class FakeStdin:
        def __init__(self, data):
            self.buffer = BytesIO(data)

    monkeypatch.setattr(sys, "stdin", FakeStdin(raw))
    rc, out, _ = _run(["-", "--format", "json"], capsys)
    assert rc == EXIT_OK
    data = json.loads(out)
    assert data["row_count"] == 4


def test_cli_mixed_int_string_becomes_string(mixed_int_string_csv: Path, capsys):
    rc, out, _ = _run(
        [str(mixed_int_string_csv), "--format", "json"], capsys
    )
    assert rc == EXIT_OK
    data = json.loads(out)
    assert data["columns"][0]["type"] == "string"
