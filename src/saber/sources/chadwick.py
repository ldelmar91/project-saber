"""The Chadwick Register: maps player IDs between sources. Never a source of stats."""

from __future__ import annotations

import csv
from pathlib import Path

import duckdb

from saber.db import transaction
from saber.download import RemoteFile
from saber.raw_load import LoadError, load_csv

BASE_URL = "https://raw.githubusercontent.com/chadwickbureau/register/master/data/"
# The register is split into 16 files by the first character of each person's key.
PARTS = "0123456789abcdef"
ID_COLUMNS = ("key_person", "key_retro", "key_mlbam", "key_fangraphs", "key_bbref")


def people_files(raw_dir: Path) -> list[RemoteFile]:
    """Return the register's people files. They cover all seasons, so there is no season folder."""
    return [
        RemoteFile(
            url=f"{BASE_URL}people-{part}.csv",
            path=raw_dir / "chadwick" / f"people-{part}.csv",
            check=check_people_csv,
        )
        for part in PARTS
    ]


def load(
    con: duckdb.DuckDBPyConnection, raw_dir: Path, season: int, edition: str | None = None
) -> dict[str, int]:
    """Replace the whole register, and return the rows loaded. It has no seasons to choose from.

    `edition` is the date of an older copy in chadwick_history/, for replaying a past season with
    the links that existed then. Needs the table from db.create_raw_tables. Raises LoadError when
    a file or column is missing or an ID links to two others, and duckdb.Error when a value
    doesn't fit its column.
    """
    paths = [file.path for file in people_files(raw_dir)]
    if edition:
        paths = [raw_dir / "chadwick_history" / edition / path.name for path in paths]
    missing = [path.name for path in paths if not path.exists()]
    if missing:
        raise LoadError(
            f"{paths[0].parent} is missing {', '.join(missing)}. Run `saber fetch` first"
        )
    with transaction(con):
        rows = load_csv(con, paths, "chadwick_people")
        _check_links(con)
    return {"chadwick_people": rows}


def _check_links(con: duckdb.DuckDBPyConnection) -> None:
    """Raise LoadError if an MLB ID has two Retrosheet IDs, or the reverse."""
    repeats = con.execute("""
        select 'MLB ID ' || key_mlbam from raw.chadwick_people
        where key_mlbam is not null group by key_mlbam having count(*) > 1
        union all
        select 'Retrosheet ID ' || key_retro from raw.chadwick_people
        where key_retro is not null group by key_retro having count(*) > 1
        order by 1 limit 5
    """).fetchall()
    if repeats:
        raise LoadError(f"the register repeats {', '.join(row[0] for row in repeats)}")


def check_people_csv(body: bytes) -> str | None:
    """Return a problem if the header lacks an ID column we match on, else None."""
    header = body.split(b"\n", 1)[0].decode("utf-8-sig", errors="replace").strip()
    columns = next(csv.reader([header]), [])
    missing = [c for c in ID_COLUMNS if c not in columns]
    return f"CSV header is missing {', '.join(missing)}" if missing else None
