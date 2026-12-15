"""The Chadwick Register: maps player IDs between sources. Never a source of stats."""

from __future__ import annotations

import csv
from pathlib import Path

from saber.download import RemoteFile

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


def check_people_csv(body: bytes) -> str | None:
    """Return a problem if the header lacks an ID column we match on, else None."""
    header = body.split(b"\n", 1)[0].decode("utf-8-sig", errors="replace").strip()
    columns = next(csv.reader([header]), [])
    missing = [c for c in ID_COLUMNS if c not in columns]
    return f"CSV header is missing {', '.join(missing)}" if missing else None
