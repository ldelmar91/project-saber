"""Baseball Savant pitch data: one row per pitch. Private use only, never republished."""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Mapping, Sequence
from datetime import date, timedelta
from pathlib import Path

import duckdb

from saber.config import SEASON, SEASON_END, SEASON_START, SEASON_WINDOWS
from saber.db import transaction
from saber.download import FetchError, FetchResult, PoliteClient, write_cache_file
from saber.raw_load import CSV_OPTIONS, LoadError, load_csv

URL = "https://baseballsavant.mlb.com/statcast_search/csv"
# Savant cuts a result off at 25,000 rows without saying so. A full day of games is about 4,800
# pitches (checked Dec 15, 2026), so five days fit.
ROW_LIMIT = 25_000
DAYS_PER_FILE = 5
# Columns the warehouse relies on. Savant names 119 in all, and the cached files keep them all.
REQUIRED = {
    "game_pk", "at_bat_number", "pitch_number", "game_date", "game_type", "batter", "pitcher",
    "type", "events", "launch_speed", "launch_angle", "estimated_woba_using_speedangle",
    "woba_denom",
}  # fmt: skip
# A column of ours that the files don't have (sql/raw/16_savant_pitches.sql).
COMPUTED = {"des_says_bunt": "des ilike '%bunt%'"}


def date_ranges(start: date, end: date) -> list[tuple[date, date]]:
    """Split start..end, inclusive, into ranges of DAYS_PER_FILE days. The last can be shorter."""
    step = timedelta(days=DAYS_PER_FILE)
    ranges = []
    while start <= end:
        ranges.append((start, min(start + step - timedelta(days=1), end)))
        start += step
    return ranges


def range_file(raw_dir: Path, season: int, start: date, end: date) -> Path:
    """Return the cache path of one date range."""
    return raw_dir / "savant" / str(season) / f"{start}_{end}.csv"


def fetch(
    client: PoliteClient,
    raw_dir: Path,
    season: int,
    *,
    refresh: bool = False,
    log: Callable[[str], None] = print,
) -> FetchResult:
    """Download a season's regular-season pitches, one CSV per date range.

    Skips files already cached unless `refresh` is set, so a rerun resumes where it stopped. A
    file is written only if it passes its checks. Raises FetchError, without retrying, when
    Savant refuses the request, sends something other than pitches, or may have cut rows off.
    """
    window = SEASON_WINDOWS.get(season)
    if window is None:
        raise FetchError(f"Savant needs the dates of the {season} season (config.SEASON_WINDOWS)")
    result = FetchResult()
    for start, end in date_ranges(window.start, window.end):
        path = range_file(raw_dir, season, start, end)
        if path.exists() and not refresh:
            result.cached += 1
            log(f"cached      {path}")
            continue
        query = {
            "all": "true", "type": "details", "player_type": "pitcher", "hfGT": "R|",
            "hfSea": f"{season}|", "game_date_gt": start.isoformat(),
            "game_date_lt": end.isoformat(),
        }  # fmt: skip
        # Accept any body here: retrying a page that isn't a CSV would only press a site that
        # may be blocking us. count_pitches raises instead.
        body = client.get_checked(URL, lambda _: None, query)
        pitches = count_pitches(body, start, end)
        write_cache_file(path, body)
        result.downloaded += 1
        log(f"downloaded  {path}  ({pitches:,} pitches)")
    return result


def load(con: duckdb.DuckDBPyConnection, raw_dir: Path, season: int) -> dict[str, int]:
    """Replace one season of pitches, and return the rows loaded.

    Needs the tables from db.create_raw_tables. Raises LoadError when a date range or column is
    missing or a file may be cut off, and duckdb.Error when a value doesn't fit its column or a
    pitch appears twice.
    """
    if season != SEASON:
        raise LoadError(f"Savant is set up for {SEASON} only, not {season}")
    paths = [range_file(raw_dir, season, *days) for days in date_ranges(SEASON_START, SEASON_END)]
    missing = [path.name for path in paths if not path.exists()]
    if missing:
        raise LoadError(
            f"{paths[0].parent} is missing {len(missing)} files, starting with {missing[0]}. "
            "Run `saber fetch --source savant` first"
        )
    _check_row_limit(con, paths)
    with transaction(con):
        return {
            "savant_pitches": load_csv(
                con, paths, "savant_pitches", season=season, computed=COMPUTED
            )
        }


def load_games(
    con: duckdb.DuckDBPyConnection, raw_dir: Path, season: int, games: Mapping[int, date]
) -> list[int]:
    """Replace the pitches of these games, and return the games Savant has no pitches for.

    For a season in progress. `games` gives each finished game's official date, by game_pk. That
    is the date Savant files a suspended game's pitches under, even those thrown when it resumed.
    Other games in the files are left out, so a game that isn't finished never counts. A date
    range that isn't cached leaves its games without pitches. Raises as `load` does.
    """
    window = SEASON_WINDOWS[season]
    paths = [
        path
        for start, end in date_ranges(window.start, window.end)
        if any(start <= day <= end for day in games.values())
        and (path := range_file(raw_dir, season, start, end)).exists()
    ]
    if not paths:
        return sorted(games)
    _check_row_limit(con, paths)
    with transaction(con):
        load_csv(
            con, paths, "savant_pitches", season=season, computed=COMPUTED,
            only=("game_pk", list(games)),
        )  # fmt: skip
    found = con.execute(
        "select distinct game_pk from raw.savant_pitches where season = ?", [season]
    ).fetchall()
    return sorted(games.keys() - {row[0] for row in found})


def _check_row_limit(con: duckdb.DuckDBPyConnection, paths: Sequence[Path]) -> None:
    """Raise LoadError if a file may be cut off. `fetch` checks too, but not a file got by hand."""
    cut_off = con.execute(
        f"select filename from read_csv(?, {CSV_OPTIONS}, filename = true) "
        "group by filename having count(*) >= ? order by filename",
        [[str(path) for path in paths], ROW_LIMIT],
    ).fetchall()
    if cut_off:
        raise LoadError(f"{cut_off[0][0]} reaches Savant's row limit, so split its date range")


def count_pitches(body: bytes, start: date, end: date) -> int:
    """Return how many pitches a Savant CSV holds.

    Raises FetchError if it isn't a pitch file, may be cut off, repeats a pitch, or holds
    anything but regular-season pitches from start..end.
    """
    where = f"Savant {start} to {end}"
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig", errors="replace"), newline=""))
    missing = REQUIRED - set(reader.fieldnames or [])
    if missing:
        raise FetchError(
            f"{where}: not a pitch file (no {', '.join(sorted(missing))}). Savant may be "
            "blocking scripts or may have changed its format. Download this range by hand"
        )
    rows, pitches = 0, set()
    for row in reader:
        rows += 1
        pitches.add((row["game_pk"], row["at_bat_number"], row["pitch_number"]))
        # ISO dates sort as text.
        if row["game_type"] != "R" or not start.isoformat() <= row["game_date"] <= end.isoformat():
            raise FetchError(f"{where}: got a {row['game_type']} pitch from {row['game_date']}")
    if rows >= ROW_LIMIT:
        raise FetchError(f"{where}: {rows:,} rows reaches the limit, so split this range")
    if not rows:
        raise FetchError(f"{where}: no pitches")
    if len(pitches) != rows:
        raise FetchError(f"{where}: {rows - len(pitches):,} repeated pitches")
    return rows
