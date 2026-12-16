"""Measure what each source costs: download size, load time, rows and database size.

Everything is loaded into a new temporary database, so the real one is neither read nor changed.
"""

from __future__ import annotations

import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

import duckdb

from saber.db import connect, create_raw_tables
from saber.sources import mlb_schedule
from saber.transform import run_transforms

Loader = Callable[[duckdb.DuckDBPyConnection, Path, int], dict[str, int]]


@dataclass(frozen=True)
class StepSize:
    """One source's load, or the transforms. The transforms download nothing."""

    name: str
    download_bytes: int
    seconds: float
    rows: int
    database_bytes: int


def cached_files(raw_dir: Path, source: str, season: int) -> list[Path]:
    """Return a source's cached files: the season's own, or all of them if not split by season."""
    if source == "mlb_schedule":
        return mlb_schedule.cached_days(raw_dir, season)
    folder = raw_dir / source
    by_season = folder / str(season)
    root = by_season if by_season.is_dir() else folder
    return [path for path in root.rglob("*") if path.is_file()]


def used_bytes(con: duckdb.DuckDBPyConnection) -> int:
    """Return the space the data takes in the database file, leaving out free blocks."""
    con.execute("checkpoint")  # write everything to the file first
    query = "select block_size * used_blocks from pragma_database_size()"
    return con.execute(query).fetchone()[0]


def measure(raw_dir: Path, season: int, loaders: Mapping[str, Loader]) -> list[StepSize]:
    """Load every source, run the transforms, and return the size of each step, in order.

    Raises LoadError when a source's files are missing.
    """
    with (
        tempfile.TemporaryDirectory() as folder,
        connect(Path(folder) / "size.duckdb") as con,
    ):
        create_raw_tables(con)
        before = used_bytes(con)
        steps = []

        def record(name: str, download_bytes: int, run: Callable[[], dict[str, int]]) -> None:
            nonlocal before
            start = time.perf_counter()
            rows = sum(run().values())
            after = used_bytes(con)  # writing to disk is part of the load time
            seconds = time.perf_counter() - start
            steps.append(StepSize(name, download_bytes, seconds, rows, after - before))
            before = after

        for source, load in loaders.items():
            size = sum(path.stat().st_size for path in cached_files(raw_dir, source, season))
            record(source, size, lambda load=load: load(con, raw_dir, season))
        record("transform", 0, lambda: run_transforms(con))
    return steps


def format_report(steps: list[StepSize]) -> str:
    """Return the steps and their total as a markdown table. MB means 1,000,000 bytes."""
    total = StepSize(
        "total",
        sum(s.download_bytes for s in steps),
        sum(s.seconds for s in steps),
        sum(s.rows for s in steps),
        sum(s.database_bytes for s in steps),
    )
    lines = ["| Step | Download MB | Seconds | Rows | Database MB |", "|---|---:|---:|---:|---:|"]
    lines += [
        f"| {s.name} | {s.download_bytes / 1e6:,.1f} | {s.seconds:,.1f} | {s.rows:,} "
        f"| {s.database_bytes / 1e6:,.1f} |"
        for s in [*steps, total]
    ]
    return "\n".join(lines)
