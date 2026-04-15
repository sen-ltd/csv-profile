"""Formatter snapshot-ish tests."""

from __future__ import annotations

import json

from csv_profile.formatters import format_human, format_json, format_markdown
from csv_profile.stats import ProfileResult, compute_column_stats


def _sample() -> ProfileResult:
    c1 = compute_column_stats("id", "int", ["1", "2", "3"])
    c2 = compute_column_stats("name", "string", ["alice", "bob", "carol"])
    return ProfileResult(
        row_count=3,
        column_count=2,
        delimiter=",",
        encoding="utf-8",
        total_nulls=0,
        estimated_bytes=42,
        columns=[c1, c2],
    )


def test_human_mentions_counts():
    out = format_human(_sample())
    assert "rows=3" in out
    assert "cols=2" in out
    assert "id" in out
    assert "name" in out
    assert "int" in out
    assert "string" in out


def test_json_is_valid_and_sorted():
    out = format_json(_sample())
    parsed = json.loads(out)
    assert parsed["row_count"] == 3
    assert parsed["columns"][0]["name"] == "id"
    assert parsed["columns"][0]["type"] == "int"
    # Keys sorted alphabetically gives a stable diff in CI.
    top_keys = list(parsed.keys())
    assert top_keys == sorted(top_keys)


def test_markdown_has_table_structure():
    out = format_markdown(_sample())
    assert "| Column | Type |" in out
    assert "| `id` | int |" in out
    assert "| `name` | string |" in out


def test_markdown_escapes_pipe_in_example():
    c = compute_column_stats("x", "string", ["a|b", "c|d"])
    r = ProfileResult(
        row_count=2, column_count=1, delimiter=",", encoding="utf-8",
        total_nulls=0, estimated_bytes=10, columns=[c],
    )
    out = format_markdown(r)
    # Escaped pipe — no row break.
    assert "a\\|b" in out
