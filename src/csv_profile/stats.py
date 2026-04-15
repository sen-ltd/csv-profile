"""Per-column statistics.

Pure functions over already-typed data. The inferrer tells us what each
column is; stats.py knows which numbers make sense for which type.
"""

from __future__ import annotations

import statistics
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from csv_profile.inferrer import coerce_value, is_null

# Maximum number of example values shown in output. Small, because most users
# skim — if you want the full distribution use --format json.
_EXAMPLE_LIMIT = 3
# Maximum characters shown per example, to keep terminal output tidy.
_EXAMPLE_MAX_LEN = 40


@dataclass
class ColumnStats:
    """Everything we know about one column after a single pass."""

    name: str
    inferred_type: str
    count: int = 0
    null_count: int = 0
    distinct_count: int = 0
    min: Any = None
    max: Any = None
    mean: float | None = None
    median: float | None = None
    stdev: float | None = None
    min_length: int | None = None
    max_length: int | None = None
    most_common_value: str | None = None
    most_common_count: int = 0
    examples: list[str] = field(default_factory=list)


@dataclass
class ProfileResult:
    """The top-level output of a profile run."""

    row_count: int
    column_count: int
    delimiter: str
    encoding: str
    total_nulls: int
    estimated_bytes: int
    columns: list[ColumnStats]


def _truncate(s: str) -> str:
    if len(s) <= _EXAMPLE_MAX_LEN:
        return s
    return s[: _EXAMPLE_MAX_LEN - 1] + "…"


def _format_value(v: Any) -> Any:
    """JSON-friendly rendering for stats. Dates stringify via isoformat so
    round-tripping through `json.loads` gives back the original literal."""
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    return v


def compute_column_stats(
    name: str,
    type_name: str,
    raw_values: list[str],
) -> ColumnStats:
    """Run the second pass: coerce each value and compute the stats that
    make sense for this column's type."""
    stats = ColumnStats(name=name, inferred_type=type_name, count=len(raw_values))

    # Collect typed (non-null) values and their raw string forms in parallel.
    typed: list[Any] = []
    raw_non_null: list[str] = []
    for raw in raw_values:
        if is_null(raw):
            stats.null_count += 1
            continue
        typed.append(coerce_value(raw, type_name))
        raw_non_null.append(raw)

    if not typed:
        # All null column: nothing else to compute. examples stays empty and
        # every numeric field stays None.
        return stats

    # distinct_count and most_common run over the raw string form so that
    # "1" and "1.0" count as distinct even when they coerce to the same float.
    # That's what users actually care about when profiling a raw file — if
    # the file literally contains two spellings, the profile should say so.
    counter = Counter(raw_non_null)
    stats.distinct_count = len(counter)
    most_common = counter.most_common(1)[0]
    stats.most_common_value = most_common[0]
    stats.most_common_count = most_common[1]

    # Examples: up to three distinct values, preserving first-seen order.
    seen: set[str] = set()
    for r in raw_non_null:
        if r in seen:
            continue
        seen.add(r)
        stats.examples.append(_truncate(r))
        if len(stats.examples) >= _EXAMPLE_LIMIT:
            break

    if type_name in ("int", "float"):
        stats.min = min(typed)
        stats.max = max(typed)
        stats.mean = statistics.fmean(typed)
        stats.median = statistics.median(typed)
        # stdev needs at least two data points; fall back to 0.0 so downstream
        # formatters don't have to special-case the singleton-column case.
        stats.stdev = statistics.pstdev(typed) if len(typed) >= 2 else 0.0
    elif type_name in ("date", "datetime"):
        stats.min = min(typed)
        stats.max = max(typed)
    elif type_name == "bool":
        # No min/max, but most_common_value still carries useful info.
        pass
    else:  # string
        lengths = [len(v) for v in raw_non_null]
        stats.min_length = min(lengths)
        stats.max_length = max(lengths)

    return stats


def column_stats_to_dict(c: ColumnStats) -> dict:
    """Stable JSON-friendly dict representation."""
    return {
        "name": c.name,
        "type": c.inferred_type,
        "count": c.count,
        "null_count": c.null_count,
        "distinct_count": c.distinct_count,
        "min": _format_value(c.min),
        "max": _format_value(c.max),
        "mean": c.mean,
        "median": c.median,
        "stdev": c.stdev,
        "min_length": c.min_length,
        "max_length": c.max_length,
        "most_common_value": c.most_common_value,
        "most_common_count": c.most_common_count,
        "examples": c.examples,
    }


def profile_to_dict(r: ProfileResult) -> dict:
    return {
        "row_count": r.row_count,
        "column_count": r.column_count,
        "delimiter": r.delimiter,
        "encoding": r.encoding,
        "total_nulls": r.total_nulls,
        "estimated_bytes": r.estimated_bytes,
        "columns": [column_stats_to_dict(c) for c in r.columns],
    }
