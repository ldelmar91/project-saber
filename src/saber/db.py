"""DuckDB helpers: open the database, create the raw tables, run a transaction."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import duckdb

from saber.config import SQL_DIR


def connect(db_path: Path | str, *, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    """Open the database file, or a temporary in-memory one when db_path is ":memory:"."""
    if not read_only and str(db_path) != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(db_path), read_only=read_only)


def create_raw_tables(con: duckdb.DuckDBPyConnection) -> None:
    """Create the raw schema and any missing tables defined in sql/raw/.

    Existing tables are left alone.
    """
    con.execute("create schema if not exists raw")
    for path in sorted((SQL_DIR / "raw").glob("*.sql")):
        con.execute(path.read_text(encoding="utf-8"))


@contextmanager
def transaction(con: duckdb.DuckDBPyConnection) -> Iterator[None]:
    """Commit if the block succeeds; undo everything in it if it raises."""
    con.begin()
    try:
        yield
    except BaseException:
        con.rollback()
        raise
    con.commit()
