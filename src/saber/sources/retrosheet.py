"""Retrosheet season files: one zip of CSVs per season, kept zipped in the cache."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from saber.download import RemoteFile

# The files the warehouse loads (design doc section 4). The zip holds others we ignore.
TABLES = ("gameinfo", "teamstats", "batting", "pitching", "plays")


def season_zip(raw_dir: Path, season: int) -> RemoteFile:
    """Return the season's zip: its URL, cache path and content check."""
    name = f"{season}csvs.zip"
    return RemoteFile(
        url=f"https://www.retrosheet.org/downloads/{season}/{name}",
        path=raw_dir / "retrosheet" / str(season) / name,
        check=lambda body: check_zip(body, season),
    )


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
