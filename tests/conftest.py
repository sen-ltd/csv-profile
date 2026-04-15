"""Fixtures: synthesize CSV files on the fly so we never commit binary data."""

from __future__ import annotations

from pathlib import Path

import pytest


def _write(tmp_path: Path, name: str, content: str, encoding: str = "utf-8") -> Path:
    p = tmp_path / name
    p.write_bytes(content.encode(encoding))
    return p


@pytest.fixture
def mixed_csv(tmp_path: Path) -> Path:
    """The canonical demo: int, string, int-with-nulls, bool, date-with-nulls."""
    content = (
        "id,name,age,active,signup\n"
        "1,alice,30,true,2024-01-15\n"
        "2,bob,25,false,2024-02-01\n"
        "3,carol,,true,2024-03-10\n"
        "4,dave,45,true,\n"
    )
    return _write(tmp_path, "users.csv", content)


@pytest.fixture
def int_csv(tmp_path: Path) -> Path:
    return _write(
        tmp_path,
        "ints.csv",
        "n\n1\n2\n3\n-42\n100\n",
    )


@pytest.fixture
def float_csv(tmp_path: Path) -> Path:
    return _write(
        tmp_path,
        "floats.csv",
        "x\n1.5\n2.0\n3.14\n-0.5\n",
    )


@pytest.fixture
def mixed_int_string_csv(tmp_path: Path) -> Path:
    """An 'all-or-nothing' test: one bad row demotes the whole column."""
    return _write(
        tmp_path,
        "mix.csv",
        "n\n1\n2\nthree\n4\n",
    )


@pytest.fixture
def tab_csv(tmp_path: Path) -> Path:
    return _write(
        tmp_path,
        "tab.tsv",
        "a\tb\tc\n1\tfoo\t2024-01-01\n2\tbar\t2024-02-02\n",
    )


@pytest.fixture
def bom_csv(tmp_path: Path) -> Path:
    """A utf-8 file with a leading BOM — triggers the utf-8-sig fallback."""
    return _write(
        tmp_path,
        "bom.csv",
        "id,name\n1,alice\n2,bob\n",
        encoding="utf-8-sig",
    )


@pytest.fixture
def latin1_csv(tmp_path: Path) -> Path:
    """A file that utf-8 cannot decode but latin-1 can."""
    return _write(
        tmp_path,
        "latin1.csv",
        "id,city\n1,café\n2,zürich\n",
        encoding="latin-1",
    )


@pytest.fixture
def datetime_csv(tmp_path: Path) -> Path:
    return _write(
        tmp_path,
        "dt.csv",
        "t\n2024-01-15T10:30:00\n2024-01-16T11:45:30\n",
    )


@pytest.fixture
def all_null_csv(tmp_path: Path) -> Path:
    return _write(
        tmp_path,
        "nulls.csv",
        "a,b\n,\n,\n",
    )
