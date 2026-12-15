"""The Lahman Baseball Database: season totals, team records and names. Downloaded by hand."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import duckdb

from saber.db import transaction

DOWNLOAD_PAGE = "https://sabr.org/lahman-database/"


class LoadError(RuntimeError):
    """The cached files can't be loaded as they are; the database is unchanged."""


@dataclass(frozen=True)
class SourceTable:
    """One Lahman file and the raw table it fills."""

    file: str
    table: str
    by_season: bool = True  # False: the file has no yearID, so the table is replaced whole


TABLES = (
    SourceTable("Batting.csv", "lahman_batting"),
    SourceTable("Pitching.csv", "lahman_pitching"),
    SourceTable("Fielding.csv", "lahman_fielding"),
    SourceTable("Teams.csv", "lahman_teams"),
    SourceTable("People.csv", "lahman_people", by_season=False),
)


def load(con: duckdb.DuckDBPyConnection, raw_dir: Path, season: int) -> dict[str, int]:
    """Replace one season in every Lahman table, and return the rows loaded per table.

    Needs the tables from db.create_raw_tables. All files load in one transaction. Raises
    LoadError when a file or column is missing or the files don't cover the season, and
    duckdb.Error when a value doesn't fit its column.
    """
    folder = raw_dir / "lahman"
    missing = [t.file for t in TABLES if not (folder / t.file).exists()]
    if missing:
        raise LoadError(
            f"{folder} is missing {', '.join(missing)}. "
            f"Download the comma-delimited version by hand from {DOWNLOAD_PAGE}"
        )
    with transaction(con):
        return {t.table: _load_table(con, folder / t.file, t, season) for t in TABLES}


def _load_table(
    con: duckdb.DuckDBPyConnection, path: Path, target: SourceTable, season: int
) -> int:
    columns = _table_columns(con, target.table)
    source_names = {name: "yearID" if name == "season" else name for name in columns}
    absent = [name for name in source_names.values() if name not in _header(path)]
    if absent:
        raise LoadError(f"{path.name} is missing column {', '.join(absent)}")

    names = ", ".join(f'"{name}"' for name in columns)
    # Read everything as text, then cast to the table's types, so a bad value raises an error
    # instead of changing the type DuckDB would have guessed. Blanks are read as null.
    casts = ", ".join(f'cast("{source_names[n]}" as {kind})' for n, kind in columns.items())
    table_filter = "where season = ?" if target.by_season else ""
    file_filter = 'where cast("yearID" as integer) = ?' if target.by_season else ""
    params = [season] if target.by_season else []
    con.execute(f"delete from raw.{target.table} {table_filter}", params)
    con.execute(
        f"insert into raw.{target.table} ({names}) "
        f"select {casts} from read_csv(?, header = true, all_varchar = true) {file_filter}",
        [str(path), *params],
    )
    count = con.execute(
        f"select count(*) from raw.{target.table} {table_filter}", params
    ).fetchone()[0]
    if not count:
        what = f"{season} rows" if target.by_season else "rows"
        raise LoadError(f"{path.name} has no {what}")
    return count


def _table_columns(con: duckdb.DuckDBPyConnection, table: str) -> dict[str, str]:
    """Map each column filled from the file to its type. Names starting with _ are our own."""
    rows = con.execute(
        "select column_name, data_type from information_schema.columns "
        "where table_schema = 'raw' and table_name = ? order by ordinal_position",
        [table],
    ).fetchall()
    return {name: kind for name, kind in rows if not name.startswith("_")}


def _header(path: Path) -> list[str]:
    # utf-8-sig drops the byte order mark that some Lahman files start with.
    with path.open(encoding="utf-8-sig", newline="") as file:
        return next(csv.reader(file), [])
