"""Per-column statistics tests."""

from __future__ import annotations

from csv_profile.stats import compute_column_stats


def test_int_stats():
    s = compute_column_stats("n", "int", ["1", "2", "3", "4", "5"])
    assert s.min == 1
    assert s.max == 5
    assert s.mean == 3.0
    assert s.median == 3
    assert s.null_count == 0
    assert s.distinct_count == 5


def test_null_count():
    s = compute_column_stats("n", "int", ["1", "", "2", ""])
    assert s.null_count == 2
    assert s.count == 4
    assert s.min == 1
    assert s.max == 2


def test_distinct_count_counts_raw_forms():
    # "1" and "1.0" count as distinct even at the string level.
    s = compute_column_stats("n", "float", ["1", "1.0", "2"])
    assert s.distinct_count == 3


def test_string_min_max_length():
    s = compute_column_stats("name", "string", ["a", "abc", "ab"])
    assert s.min_length == 1
    assert s.max_length == 3


def test_string_has_no_numeric_stats():
    s = compute_column_stats("name", "string", ["a", "b", "c"])
    assert s.mean is None
    assert s.median is None


def test_all_null_column_returns_empty_stats():
    s = compute_column_stats("x", "string", ["", "", ""])
    assert s.null_count == 3
    assert s.distinct_count == 0
    assert s.min is None
    assert s.max is None


def test_most_common_value():
    s = compute_column_stats("flag", "bool", ["true", "true", "false", "true"])
    assert s.most_common_value == "true"
    assert s.most_common_count == 3


def test_float_stdev_non_zero():
    s = compute_column_stats("x", "float", ["1.0", "2.0", "3.0", "4.0"])
    assert s.stdev is not None and s.stdev > 0


def test_singleton_float_stdev_zero():
    s = compute_column_stats("x", "float", ["1.0"])
    assert s.stdev == 0.0


def test_examples_capped():
    s = compute_column_stats("n", "int", ["1", "2", "3", "4", "5"])
    assert len(s.examples) == 3
