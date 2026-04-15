"""CSV loading: encoding fallback + delimiter sniffing.

No chardet, no charset-normalizer. We try a short list of encodings
(utf-8 → utf-8-sig → latin-1) and give up honestly if none work. `latin-1`
as the last fallback almost always "works" because every byte is a valid
code point, but the result may be mojibake if the true encoding was (say)
Shift-JIS. The CLI's `--encoding` override is the escape hatch.

Delimiter detection is delegated to `csv.Sniffer`, which trials candidate
delimiters against the first ~1 KB and picks the one with the most
consistent column count. It handles comma, tab, semicolon, pipe.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Sequence


class ReaderError(Exception):
    """Raised for any problem reading a CSV: missing file, bad encoding,
    malformed rows."""


@dataclass
class CsvMeta:
    """Detected metadata about a CSV file, filled in during the read."""

    path: str
    encoding: str
    delimiter: str
    headers: list[str]


# Candidate encodings, in order. utf-8-sig strips the BOM if present and
# otherwise behaves identically to utf-8, so trying it first means BOM'd
# exports (hello Excel) come back with a clean first header. We keep plain
# utf-8 in the list for symmetry even though it's effectively a no-op after
# utf-8-sig has already succeeded. latin-1 is the no-fail bottom of the
# ladder — every byte is a valid code point, so it always "decodes" even
# if the true encoding was Shift-JIS and the result is mojibake.
_FALLBACK_ENCODINGS: tuple[str, ...] = ("utf-8-sig", "utf-8", "latin-1")


def _decode_bytes(raw: bytes, encoding: str | None) -> tuple[str, str]:
    """Return (decoded_text, used_encoding). If the caller forces an encoding
    we trust them and propagate the error. Otherwise we walk the fallback
    list and return the first one that works."""
    if encoding is not None:
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError as exc:
            raise ReaderError(
                f"could not decode as {encoding}: {exc}"
            ) from exc

    errors: list[str] = []
    for enc in _FALLBACK_ENCODINGS:
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError as exc:
            errors.append(f"{enc}: {exc}")
    raise ReaderError(
        "could not decode with any of "
        f"{', '.join(_FALLBACK_ENCODINGS)}. Try --encoding <name>. "
        f"Details: {'; '.join(errors)}"
    )


def _sniff_delimiter(sample: str) -> str:
    """Ask csv.Sniffer for its best guess. If the sample is too small or
    weird, default to comma — CSV by name."""
    if not sample.strip():
        return ","
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
        return dialect.delimiter
    except csv.Error:
        return ","


def load_csv_text(
    path: str | Path | None,
    *,
    encoding: str | None = None,
    stdin_bytes: bytes | None = None,
) -> tuple[str, str]:
    """Read the file bytes and decode. Pass `path=None` and `stdin_bytes` to
    read from stdin. Returns (text, used_encoding)."""
    if stdin_bytes is not None:
        return _decode_bytes(stdin_bytes, encoding)

    p = Path(path)  # type: ignore[arg-type]
    if not p.exists():
        raise ReaderError(f"{p}: file not found")
    if not p.is_file():
        raise ReaderError(f"{p}: not a regular file")
    return _decode_bytes(p.read_bytes(), encoding)


def read_csv_rows(
    text: str,
    *,
    delimiter: str | None = None,
    select_columns: Sequence[str] | None = None,
    sample: int | None = None,
) -> tuple[CsvMeta, Iterator[list[str]]]:
    """Parse CSV text into (metadata, row-iterator).

    The row iterator yields lists of strings aligned to `meta.headers`. If
    `select_columns` is given, rows and headers are both narrowed to that
    subset (in the order the user requested). If `sample` is given, only the
    first N rows are yielded.

    Note that metadata returned here is partial: `path` is left as the empty
    string because this function doesn't know where the text came from.
    """
    if delimiter is None:
        delimiter = _sniff_delimiter(text[:1024])

    # csv.reader is lenient about trailing newlines but chokes on a totally
    # empty file — handle that explicitly.
    if not text.strip():
        return CsvMeta(path="", encoding="", delimiter=delimiter, headers=[]), iter([])

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    try:
        raw_headers = next(reader)
    except StopIteration:
        return CsvMeta(path="", encoding="", delimiter=delimiter, headers=[]), iter([])

    headers = [h.strip() for h in raw_headers]

    if select_columns is not None:
        missing = [c for c in select_columns if c not in headers]
        if missing:
            raise ReaderError(
                f"columns not found in header: {', '.join(missing)}"
            )
        keep_idx = [headers.index(c) for c in select_columns]
        headers_out = list(select_columns)
    else:
        keep_idx = list(range(len(headers)))
        headers_out = headers

    meta = CsvMeta(path="", encoding="", delimiter=delimiter, headers=headers_out)

    def _iter() -> Iterator[list[str]]:
        n = len(headers)
        emitted = 0
        for lineno, raw in enumerate(reader, start=2):
            if len(raw) != n:
                raise ReaderError(
                    f"line {lineno}: expected {n} columns, got {len(raw)}"
                )
            yield [raw[i] for i in keep_idx]
            emitted += 1
            if sample is not None and emitted >= sample:
                return

    return meta, _iter()
