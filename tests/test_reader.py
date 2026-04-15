"""Reader unit tests — encoding, delimiter sniffing, column selection."""

from __future__ import annotations

from pathlib import Path

import pytest

from csv_profile.reader import ReaderError, load_csv_text, read_csv_rows


def test_load_utf8(mixed_csv: Path):
    text, enc = load_csv_text(mixed_csv)
    # utf-8-sig handles both BOM'd and BOM-less files, so plain utf-8 text
    # comes back labelled utf-8-sig — same bytes, no practical difference.
    assert enc == "utf-8-sig"
    assert "alice" in text


def test_load_bom_file_via_fallback(bom_csv: Path):
    text, enc = load_csv_text(bom_csv)
    assert enc == "utf-8-sig"
    # The BOM must be stripped — the first header should be 'id', not '\ufeffid'.
    assert text.splitlines()[0] == "id,name"


def test_load_latin1_fallback(latin1_csv: Path):
    text, enc = load_csv_text(latin1_csv)
    assert enc == "latin-1"
    assert "café" in text


def test_load_forced_encoding(bom_csv: Path):
    # Forcing utf-8 on a BOM file will NOT strip the BOM — caller's choice.
    text, enc = load_csv_text(bom_csv, encoding="utf-8")
    assert enc == "utf-8"


def test_load_missing_file(tmp_path: Path):
    with pytest.raises(ReaderError):
        load_csv_text(tmp_path / "nope.csv")


def test_sniff_comma():
    text = "a,b,c\n1,2,3\n4,5,6\n"
    meta, _ = read_csv_rows(text)
    assert meta.delimiter == ","
    assert meta.headers == ["a", "b", "c"]


def test_sniff_tab():
    text = "a\tb\tc\n1\t2\t3\n4\t5\t6\n"
    meta, _ = read_csv_rows(text)
    assert meta.delimiter == "\t"


def test_delimiter_override():
    text = "a;b;c\n1;2;3\n"
    meta, _ = read_csv_rows(text, delimiter=";")
    assert meta.delimiter == ";"
    assert meta.headers == ["a", "b", "c"]


def test_sample_limits_row_count():
    text = "n\n1\n2\n3\n4\n5\n"
    _, rows = read_csv_rows(text, sample=2)
    assert len(list(rows)) == 2


def test_select_columns_narrows():
    text = "a,b,c\n1,2,3\n4,5,6\n"
    meta, rows = read_csv_rows(text, select_columns=["a", "c"])
    assert meta.headers == ["a", "c"]
    assert list(rows) == [["1", "3"], ["4", "6"]]


def test_select_columns_missing():
    text = "a,b\n1,2\n"
    with pytest.raises(ReaderError):
        meta, rows = read_csv_rows(text, select_columns=["nope"])
        list(rows)


def test_malformed_row_raises():
    text = "a,b,c\n1,2\n"
    _, rows = read_csv_rows(text)
    with pytest.raises(ReaderError):
        list(rows)


def test_empty_file_returns_empty():
    meta, rows = read_csv_rows("")
    assert meta.headers == []
    assert list(rows) == []
