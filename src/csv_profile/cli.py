"""Command-line interface.

Exit codes:
  0  profile succeeded
  1  file not found / encoding failure / malformed CSV
  2  bad arguments
"""

from __future__ import annotations

import argparse
import sys

from csv_profile.formatters import FORMATTERS
from csv_profile.inferrer import infer_column_type
from csv_profile.reader import ReaderError, load_csv_text, read_csv_rows
from csv_profile.stats import ProfileResult, compute_column_stats

EXIT_OK = 0
EXIT_IO = 1
EXIT_ARGS = 2


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="csv-profile",
        description=(
            "Profile a CSV: row count, per-column type inference, "
            "null counts, distinct counts, and summary statistics."
        ),
    )
    p.add_argument(
        "file",
        help="Path to a CSV file, or '-' to read from stdin",
    )
    p.add_argument(
        "--delimiter",
        default=None,
        help=(
            "Field delimiter (default: auto-detect from the first 1 KB "
            "via csv.Sniffer). Use $'\\t' for tab."
        ),
    )
    p.add_argument(
        "--encoding",
        default=None,
        help=(
            "Force a specific encoding (default: try utf-8, utf-8-sig, "
            "then latin-1 and keep the first that decodes)."
        ),
    )
    p.add_argument(
        "--sample",
        type=int,
        default=None,
        metavar="N",
        help="Only profile the first N rows (useful for huge files)",
    )
    p.add_argument(
        "--columns",
        default=None,
        help=(
            "Comma-separated list of column names to include "
            "(default: all columns)"
        ),
    )
    p.add_argument(
        "--format",
        choices=list(FORMATTERS.keys()),
        default="human",
        help="Output format (default: human)",
    )
    return p


def _profile(
    text: str,
    *,
    encoding: str,
    delimiter: str | None,
    select_columns: list[str] | None,
    sample: int | None,
) -> ProfileResult:
    meta, row_iter = read_csv_rows(
        text,
        delimiter=delimiter,
        select_columns=select_columns,
        sample=sample,
    )

    # First pass: materialize the column buffers. We explicitly do NOT stream
    # through a single-pass online algorithm — the article goes into why. For
    # a profile the simple two-pass impl (collect once, infer, then compute
    # stats from the already-typed values) is easier to reason about and
    # completely fine for anything that fits in RAM. `--sample` exists for
    # when it doesn't.
    columns: list[list[str]] = [[] for _ in meta.headers]
    row_count = 0
    for row in row_iter:
        for i, value in enumerate(row):
            columns[i].append(value)
        row_count += 1

    # Infer + compute stats, column by column.
    col_stats = []
    total_nulls = 0
    for name, raw_values in zip(meta.headers, columns):
        type_name = infer_column_type(raw_values)
        stats = compute_column_stats(name, type_name, raw_values)
        total_nulls += stats.null_count
        col_stats.append(stats)

    return ProfileResult(
        row_count=row_count,
        column_count=len(meta.headers),
        delimiter=meta.delimiter,
        encoding=encoding,
        total_nulls=total_nulls,
        # len(text.encode(encoding)) would be exact; len(text) times 1-4 bytes
        # is a lie. We pick utf-8 reencoding as the estimate — fast enough and
        # it's what most CSVs get stored as.
        estimated_bytes=len(text.encode("utf-8", errors="replace")),
        columns=col_stats,
    )


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    # Let argparse handle its own exit on --help so we stay a well-behaved CLI.
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # argparse uses 2 for arg errors already.
        return int(exc.code) if exc.code is not None else EXIT_ARGS

    # Allow literal "\t" in shells that don't support $'\t'.
    delimiter = args.delimiter
    if delimiter == "\\t":
        delimiter = "\t"

    select_columns: list[str] | None = None
    if args.columns is not None:
        select_columns = [c.strip() for c in args.columns.split(",") if c.strip()]
        if not select_columns:
            print("csv-profile: --columns must list at least one column", file=sys.stderr)
            return EXIT_ARGS

    if args.sample is not None and args.sample <= 0:
        print("csv-profile: --sample must be a positive integer", file=sys.stderr)
        return EXIT_ARGS

    try:
        if args.file == "-":
            stdin_bytes = sys.stdin.buffer.read()
            text, used_encoding = load_csv_text(
                None, encoding=args.encoding, stdin_bytes=stdin_bytes
            )
        else:
            text, used_encoding = load_csv_text(args.file, encoding=args.encoding)

        result = _profile(
            text,
            encoding=used_encoding,
            delimiter=delimiter,
            select_columns=select_columns,
            sample=args.sample,
        )
    except ReaderError as exc:
        print(f"csv-profile: {exc}", file=sys.stderr)
        return EXIT_IO

    formatter = FORMATTERS[args.format]
    sys.stdout.write(formatter(result))
    return EXIT_OK
