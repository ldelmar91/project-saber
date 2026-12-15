"""The Lahman Baseball Database: season totals, team records and names. Downloaded by hand."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

from saber.db import transaction
from saber.raw_load import LoadError, load_csv

DOWNLOAD_PAGE = "https://sabr.org/lahman-database/"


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
        return {
            t.table: load_csv(
                con,
                [folder / t.file],
                t.table,
                season=season if t.by_season else None,
                season_column="yearID" if t.by_season else None,
            )
            for t in TABLES
        }
