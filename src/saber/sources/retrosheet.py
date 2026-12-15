"""Retrosheet season files: one zip of CSVs per season, kept zipped in the cache."""

from __future__ import annotations

import io
import tempfile
import zipfile
from pathlib import Path

import duckdb

from saber.db import transaction
from saber.download import RemoteFile
from saber.raw_load import LoadError, load_csv

# The files the warehouse loads (design doc section 4). The zip holds others we ignore.
TABLES = ("gameinfo", "teamstats", "batting", "pitching", "plays")
LOADED_TABLES = ("gameinfo", "teamstats", "batting", "pitching")  # plays come in M2 step 2


def season_zip(raw_dir: Path, season: int) -> RemoteFile:
    """Return the season's zip: its URL, cache path and content check."""
    name = f"{season}csvs.zip"
    return RemoteFile(
        url=f"https://www.retrosheet.org/downloads/{season}/{name}",
        path=raw_dir / "retrosheet" / str(season) / name,
        check=lambda body: check_zip(body, season),
    )


def load(con: duckdb.DuckDBPyConnection, raw_dir: Path, season: int) -> dict[str, int]:
    """Replace one season in every Retrosheet table, and return the rows loaded per table.

    Needs the tables from db.create_raw_tables. All files load in one transaction. Raises
    LoadError when the zip, a file or a column is missing, and duckdb.Error when a value
    doesn't fit its column.
    """
    path = season_zip(raw_dir, season).path
    if not path.exists():
        raise LoadError(f"{path} is missing. Run `saber fetch --season {season}` first")
    if problem := check_zip(path.read_bytes(), season):
        raise LoadError(f"{path}: {problem}")
    counts = {}
    with tempfile.TemporaryDirectory() as folder, transaction(con):
        with zipfile.ZipFile(path) as archive:
            for name in LOADED_TABLES:
                file = Path(archive.extract(f"{season}{name}.csv", folder))
                counts[f"retrosheet_{name}"] = load_csv(
                    con,
                    [file],
                    f"retrosheet_{name}",
                    season=season,
                    # Only gameinfo has a season column. The other files hold one season each.
                    season_column="season" if name == "gameinfo" else None,
                    date_format="%Y%m%d",
                )
    return counts


def check_zip(body: bytes, season: int) -> str | None:
    """Return a problem if the zip is damaged or lacks a file we load, else None."""
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            damaged = archive.testzip()
            names = set(archive.namelist())
    except zipfile.BadZipFile:
        return "response was not a valid zip"
    if damaged:
        return f"damaged file in zip: {damaged}"
    missing = [n for t in TABLES if (n := f"{season}{t}.csv") not in names]
    return f"zip is missing {', '.join(missing)}" if missing else None
