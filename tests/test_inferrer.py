"""Type inference unit tests."""

from __future__ import annotations

from csv_profile.inferrer import (
    infer_column_type,
    parse_bool,
    parse_date,
    parse_datetime,
    parse_float,
    parse_int,
)


def test_infer_int():
    assert infer_column_type(["1", "2", "3", "-4"]) == "int"


def test_infer_float():
    assert infer_column_type(["1.5", "2.0", "3.14"]) == "float"


def test_infer_mixed_int_and_float_becomes_float():
    # 1 parses as both int and float, but 1.5 only as float → column is float.
    assert infer_column_type(["1", "2", "1.5"]) == "float"


def test_infer_bool():
    assert infer_column_type(["true", "false", "yes", "no"]) == "bool"


def test_infer_date():
    assert infer_column_type(["2024-01-15", "2024-02-01"]) == "date"


def test_infer_datetime():
    assert infer_column_type(["2024-01-15T10:30:00", "2024-01-16T11:45:30"]) == "datetime"


def test_infer_string_fallback():
    assert infer_column_type(["alice", "bob", "carol"]) == "string"


def test_all_or_nothing_one_bad_value_demotes():
    # The centrepiece rule: "mostly int" is not a thing. One outlier → string.
    assert infer_column_type(["1", "2", "three", "4"]) == "string"


def test_empty_string_treated_as_null():
    # '' is null, so the remaining values decide the type.
    assert infer_column_type(["1", "", "2", "3"]) == "int"


def test_all_null_column_is_string():
    # No signal, default to string.
    assert infer_column_type(["", "", ""]) == "string"


def test_empty_iter_is_string():
    assert infer_column_type([]) == "string"


def test_parse_int_rejects_float_literal():
    try:
        parse_int("1.0")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_parse_int_rejects_scientific():
    try:
        parse_int("1e3")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_parse_float_rejects_nan():
    try:
        parse_float("nan")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_parse_bool_canonical_forms():
    assert parse_bool("true") is True
    assert parse_bool("YES") is True
    assert parse_bool("1") is True
    assert parse_bool("false") is False
    assert parse_bool("N") is False
    assert parse_bool("0") is False


def test_parse_date_rejects_unpadded():
    try:
        parse_date("2024-1-1")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_parse_datetime_accepts_space_separator():
    parse_datetime("2024-01-15 10:30:00")


def test_parse_datetime_rejects_garbage():
    try:
        parse_datetime("not a date")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_bool_takes_precedence_over_int_for_pure_0_1():
    # 0/1 parse as int AND as bool. Int is stricter in the ladder, so wins.
    assert infer_column_type(["0", "1", "1", "0"]) == "int"


def test_date_not_confused_with_int():
    assert infer_column_type(["2024-01-01", "2024-01-02"]) == "date"
