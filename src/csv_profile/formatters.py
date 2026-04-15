"""Output formatters: human, json, markdown.

Each formatter takes a ProfileResult and returns a string.
"""

from __future__ import annotations

import json

from csv_profile.stats import (
    ColumnStats,
    ProfileResult,
    column_stats_to_dict,
    profile_to_dict,
)


def _fmt_delimiter(d: str) -> str:
    return {",": "comma", "\t": "tab", ";": "semicolon", "|": "pipe"}.get(d, repr(d))


def _fmt_num(v) -> str:
    """Tidy numeric rendering: ints as-is, floats to 4 sig figs."""
    if v is None:
        return "—"
    if isinstance(v, float):
        if v == int(v):
            return f"{int(v)}"
        return f"{v:.4g}"
    return str(v)


def _fmt_stats_blob(c: ColumnStats) -> str:
    """The per-column summary line for the human formatter — the bits that
    vary by type."""
    parts: list[str] = []
    if c.inferred_type in ("int", "float"):
        parts.append(f"min={_fmt_num(c.min)}")
        parts.append(f"max={_fmt_num(c.max)}")
        parts.append(f"mean={_fmt_num(c.mean)}")
        parts.append(f"median={_fmt_num(c.median)}")
        if c.stdev is not None:
            parts.append(f"stdev={_fmt_num(c.stdev)}")
    elif c.inferred_type in ("date", "datetime"):
        parts.append(f"min={c.min}")
        parts.append(f"max={c.max}")
    elif c.inferred_type == "string":
        parts.append(f"len={c.min_length}..{c.max_length}")
    return ", ".join(parts)


def format_human(result: ProfileResult) -> str:
    out: list[str] = []
    out.append(
        f"rows={result.row_count}  cols={result.column_count}  "
        f"delimiter={_fmt_delimiter(result.delimiter)}  "
        f"encoding={result.encoding}  "
        f"nulls={result.total_nulls}  "
        f"bytes≈{result.estimated_bytes}"
    )
    out.append("")

    # Column-by-column block. We pad the name column so the type column lines
    # up, which makes scanning a wide schema much easier.
    name_width = max((len(c.name) for c in result.columns), default=4)
    type_width = max((len(c.inferred_type) for c in result.columns), default=6)

    for c in result.columns:
        name_col = c.name.ljust(name_width)
        type_col = c.inferred_type.ljust(type_width)
        null_frac = c.null_count / c.count if c.count else 0.0
        header = (
            f"  {name_col}  {type_col}  "
            f"nulls={c.null_count}/{c.count} ({null_frac:.0%})  "
            f"distinct={c.distinct_count}"
        )
        out.append(header)
        blob = _fmt_stats_blob(c)
        if blob:
            out.append(f"    {blob}")
        if c.most_common_value is not None:
            mc = c.most_common_value
            if len(mc) > 40:
                mc = mc[:39] + "…"
            out.append(
                f"    most_common={mc!r} (×{c.most_common_count})"
            )
        if c.examples:
            out.append(f"    examples={c.examples}")

    out.append("")
    return "\n".join(out)


def format_json(result: ProfileResult) -> str:
    """Machine-readable output. Sorted keys for stable diffs in CI."""
    return json.dumps(profile_to_dict(result), indent=2, sort_keys=True) + "\n"


def format_markdown(result: ProfileResult) -> str:
    """Markdown table — designed to paste straight into a PR description.

    The columns we include are the ones that fit on a reasonably-wide
    screen. For the full firehose, use --format json.
    """
    out: list[str] = []
    out.append(
        f"**{result.row_count} rows × {result.column_count} cols** — "
        f"delimiter `{_fmt_delimiter(result.delimiter)}`, "
        f"encoding `{result.encoding}`, "
        f"total nulls {result.total_nulls}, "
        f"≈{result.estimated_bytes} bytes"
    )
    out.append("")
    out.append(
        "| Column | Type | Nulls | Distinct | Min | Max | Example |"
    )
    out.append(
        "|---|---|---|---|---|---|---|"
    )
    for c in result.columns:
        d = column_stats_to_dict(c)
        if c.inferred_type in ("int", "float"):
            mn = _fmt_num(c.min)
            mx = _fmt_num(c.max)
        elif c.inferred_type in ("date", "datetime"):
            mn = str(d["min"])
            mx = str(d["max"])
        elif c.inferred_type == "string":
            mn = f"len {c.min_length}"
            mx = f"len {c.max_length}"
        else:
            mn = "—"
            mx = "—"
        example = c.examples[0] if c.examples else ""
        # Escape pipes in user data so the markdown table doesn't break.
        example = example.replace("|", "\\|")
        out.append(
            f"| `{c.name}` | {c.inferred_type} | "
            f"{c.null_count}/{c.count} | {c.distinct_count} | "
            f"{mn} | {mx} | `{example}` |"
        )
    out.append("")
    return "\n".join(out)


FORMATTERS = {
    "human": format_human,
    "json": format_json,
    "markdown": format_markdown,
}
