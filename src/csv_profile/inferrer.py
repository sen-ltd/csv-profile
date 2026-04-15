"""Type inference for CSV columns.

The rule is intentionally blunt: a column has type T only if EVERY non-null
value in that column successfully parses as T. One unparsable value demotes
the whole column to string. No "mostly int" heuristic — see README.md for why.

Type ladder, tried in order of strictness:

    int  →  float  →  bool  →  date  →  datetime  →  string

`string` is the fallback that always matches, so the column is labelled with
the strictest type that matched every value.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Iterable

# The order matters. We start from the strictest and only fall back to a looser
# type when the stricter one rejects any value. String is the universal sink.
TYPE_LADDER: tuple[str, ...] = (
    "int",
    "float",
    "bool",
    "date",
    "datetime",
    "string",
)

# Spellings we accept for booleans. Lower-cased on input before comparison.
_BOOL_TRUE = frozenset({"true", "t", "yes", "y", "1"})
_BOOL_FALSE = frozenset({"false", "f", "no", "n", "0"})

# Datetime formats we try in order. ISO 8601 with T separator is most common
# in exports; the space-separated variant shows up in SQL dumps; the ones
# with fractional seconds cover Pandas.to_csv default output.
_DATETIME_FORMATS: tuple[str, ...] = (
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%SZ",
)


def is_null(value: str, *, empty_as_null: bool = True) -> bool:
    """Empty strings are treated as nulls by default — that's how most CSV
    exports encode missing data. The CLI exposes `--empty-as-empty` to turn
    this off if you actually care about the distinction between empty and
    missing."""
    if value is None:
        return True
    if empty_as_null and value == "":
        return True
    return False


def parse_int(value: str) -> int:
    """Strict int parse: no leading whitespace, no trailing garbage, no `1_000`
    style underscores (those aren't in any CSV export I've ever seen), but we
    do accept a leading sign."""
    stripped = value.strip()
    if not stripped:
        raise ValueError("empty")
    # Reject anything Python's int() would accept that we don't want: floats,
    # hex, underscores.
    if "." in stripped or "e" in stripped.lower() or "_" in stripped:
        raise ValueError("not an int")
    return int(stripped)


def parse_float(value: str) -> float:
    """Everything Python's float() accepts EXCEPT nan/inf, which almost never
    appear in real CSVs and usually indicate a parsing bug upstream."""
    stripped = value.strip()
    if not stripped:
        raise ValueError("empty")
    lowered = stripped.lower()
    if lowered in ("nan", "inf", "-inf", "+inf", "infinity"):
        raise ValueError("nan/inf rejected")
    return float(stripped)


def parse_bool(value: str) -> bool:
    lowered = value.strip().lower()
    if lowered in _BOOL_TRUE:
        return True
    if lowered in _BOOL_FALSE:
        return False
    raise ValueError(f"not a bool: {value!r}")


def parse_date(value: str) -> date:
    """Only YYYY-MM-DD. ISO 8601 date form, unambiguous, no locale trap."""
    stripped = value.strip()
    # strptime will happily accept YYYY-M-D and still return the right date,
    # but real exports always pad, and relaxing this would make us accept
    # "2024-1-1" which then gets serialized back as "2024-01-01" — a subtle
    # round-trip surprise.
    if len(stripped) != 10 or stripped[4] != "-" or stripped[7] != "-":
        raise ValueError("not YYYY-MM-DD")
    return datetime.strptime(stripped, "%Y-%m-%d").date()


def parse_datetime(value: str) -> datetime:
    """Try a small set of common formats. No timezone support — see README
    for the honest tradeoff there."""
    stripped = value.strip()
    for fmt in _DATETIME_FORMATS:
        try:
            return datetime.strptime(stripped, fmt)
        except ValueError:
            continue
    raise ValueError(f"not a recognized datetime: {value!r}")


def _try(parser, value: str) -> bool:
    try:
        parser(value)
        return True
    except (ValueError, TypeError):
        return False


def infer_column_type(
    values: Iterable[str],
    *,
    empty_as_null: bool = True,
) -> str:
    """Walk a column's values once, return the strictest type that matches
    every non-null value.

    The implementation is "one pass, track which types are still alive". We
    start with all types still candidates and eliminate any that reject a
    value. As soon as only `string` is left we can return early.
    """
    # Candidates we're still considering. Skip 'string' — it's the sink.
    alive: set[str] = {"int", "float", "bool", "date", "datetime"}

    any_non_null = False
    for raw in values:
        if is_null(raw, empty_as_null=empty_as_null):
            continue
        any_non_null = True

        if "int" in alive and not _try(parse_int, raw):
            alive.discard("int")
        if "float" in alive and not _try(parse_float, raw):
            alive.discard("float")
        if "bool" in alive and not _try(parse_bool, raw):
            alive.discard("bool")
        if "date" in alive and not _try(parse_date, raw):
            alive.discard("date")
        if "datetime" in alive and not _try(parse_datetime, raw):
            alive.discard("datetime")

        if not alive:
            # Nothing can match; short-circuit.
            return "string"

    # If every value was null, we call it string — we have no signal to do
    # otherwise, and string is the safest default for downstream tooling.
    if not any_non_null:
        return "string"

    # Return the strictest survivor in ladder order. Note: ints also parse as
    # floats, so an all-int column has {int, float} alive and we pick int.
    for t in TYPE_LADDER:
        if t in alive:
            return t
    return "string"


def coerce_value(value: str, type_name: str):
    """Parse a value using the inferred type. Nulls come back as None."""
    if is_null(value):
        return None
    if type_name == "int":
        return parse_int(value)
    if type_name == "float":
        return parse_float(value)
    if type_name == "bool":
        return parse_bool(value)
    if type_name == "date":
        return parse_date(value)
    if type_name == "datetime":
        return parse_datetime(value)
    return value
