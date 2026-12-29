"""Baseball Savant's fielding runs by day and position, and baserunning runs by season.

Inputs for batter WAR. Private use only, never republished.
"""

from __future__ import annotations

import csv
import io
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from pathlib import Path

import duckdb

from saber.config import SEASON, SEASON_END, SEASON_START
from saber.db import transaction
from saber.download import FetchError, FetchResult, PoliteClient, write_cache_file
from saber.raw_load import LoadError, load_csv

FIELDING_URL = "https://baseballsavant.mlb.com/leaderboard/fielding-run-value"
BASERUNNING_URL = "https://baseballsavant.mlb.com/leaderboard/baserunning-run-value"
POSITIONS = {str(number) for number in range(2, 10)}  # catcher to right field
FIELDING_COLUMNS = {
    "id", "position", "range_runs", "arm_runs", "throwing_runs", "blocking_runs", "outs_total",
}  # fmt: skip
BASERUNNING_COLUMNS = {"player_id", "start_year", "end_year", "runner_runs_XB"}
MIN_RUNNERS = 400  # a season has over 600; Savant lists about 250 when it keeps to qualified ones
BY_HAND = "Savant may be blocking scripts or may have changed its format"


def season_days() -> list[date]:
    """Every day of the season, days without games included."""
    return [SEASON_START + timedelta(n) for n in range((SEASON_END - SEASON_START).days + 1)]


def day_file(raw_dir: Path, day: date) -> Path:
    """Return the cache path of one day's fielding. Its name gives the date, which its rows lack."""
    return raw_dir / "savant_fielding" / str(day.year) / "days" / f"{day}.csv"


def baserunning_file(raw_dir: Path, season: int) -> Path:
    """Return the cache path of a season's baserunning."""
    return raw_dir / "savant_fielding" / str(season) / "baserunning.csv"


def fetch(
    client: PoliteClient,
    raw_dir: Path,
    season: int,
    *,
    refresh: bool = False,
    log: Callable[[str], None] = print,
) -> FetchResult:
    """Download a season's baserunning, then its fielding, one small CSV per day.

    Skips files already cached unless `refresh` is set, so a rerun resumes where it stopped. A
    file is written only if it passes its checks. Raises FetchError, without retrying, when
    Savant refuses the request or sends something else.
    """
    if season != SEASON:
        raise FetchError(f"Savant needs the dates of the {season} season, and only {SEASON} is set")
    result = FetchResult()
    for path, url, query, count in _requests(raw_dir, season):
        if path.exists() and not refresh:
            result.cached += 1
            log(f"cached      {path}")
            continue
        # Accept any body here: retrying a page that isn't a CSV would only press a site that
        # may be blocking us. The count functions raise instead.
        body = client.get_checked(url, lambda _: None, query)
        rows = count(body)
        write_cache_file(path, body)
        result.downloaded += 1
        log(f"downloaded  {path}  ({rows:,} rows)")
    return result


def _requests(
    raw_dir: Path, season: int
) -> Iterator[tuple[Path, str, dict[str, str | int], Callable[[bytes], int]]]:
    """Each file's cache path, address, query, and the check that counts its rows."""
    query: dict[str, str | int] = {
        "csv": "true", "game_type": "Regular", "season_start": season, "season_end": season,
        "type": "Run", "split": "no", "with_team_only": 1,
        "n": 1,  # the fewest chances to list a runner: 0 gives only Savant's qualified runners
    }  # fmt: skip
    yield (
        baserunning_file(raw_dir, season),
        BASERUNNING_URL,
        query,
        lambda body: count_runners(body, season),
    )
    for day in season_days():
        query = {
            "csv": "true", "gameType": "Regular", "seasonStart": season, "seasonEnd": season,
            "dateStart": day.isoformat(), "dateEnd": day.isoformat(), "groupBy": "position",
            "minInnings": 0, "minResults": 0,
        }  # fmt: skip
        yield (
            day_file(raw_dir, day),
            FIELDING_URL,
            query,
            lambda body, day=day: count_fielders(body, day),
        )


def count_fielders(body: bytes, day: date) -> int:
    """Return how many fielder-positions a day's CSV holds: 0 on a day without games.

    Raises FetchError if it isn't a fielding file, repeats a fielder, or is incomplete. Someone
    plays every position on every out, so all eight must add up to the same number of outs.
    """
    where = f"Savant fielding {day}"
    rows = _rows(body, FIELDING_COLUMNS, where)
    if len({(row["id"], row["position"]) for row in rows}) != len(rows):
        raise FetchError(f"{where}: repeated fielders")
    outs: Counter[str] = Counter()
    for row in rows:
        outs[row["position"]] += int(row["outs_total"])
    if rows and (set(outs) != POSITIONS or len(set(outs.values())) != 1):
        raise FetchError(f"{where}: positions have different outs, so rows are missing: {outs}")
    return len(rows)


def count_runners(body: bytes, season: int) -> int:
    """Return how many runners a season's CSV holds, or raise FetchError if it isn't that."""
    where = f"Savant baserunning {season}"
    rows = _rows(body, BASERUNNING_COLUMNS, where)
    if len(rows) < MIN_RUNNERS:
        raise FetchError(f"{where}: only {len(rows)} runners, so most of them are missing")
    if len({row["player_id"] for row in rows}) != len(rows):
        raise FetchError(f"{where}: repeated runners")
    if {(row["start_year"], row["end_year"]) for row in rows} != {(str(season), str(season))}:
        raise FetchError(f"{where}: holds another season")
    return len(rows)


def _rows(body: bytes, required: set[str], where: str) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig", errors="replace"), newline=""))
    if missing := required - set(reader.fieldnames or []):
        raise FetchError(f"{where}: no column {', '.join(sorted(missing))}. {BY_HAND}")
    return list(reader)


def load(con: duckdb.DuckDBPyConnection, raw_dir: Path, season: int) -> dict[str, int]:
    """Replace one season of fielding and baserunning, and return the rows loaded per table.

    Needs the tables from db.create_raw_tables. Raises LoadError when a file or column is
    missing, and duckdb.Error when a value doesn't fit its column or a fielder appears twice.
    """
    if season != SEASON:
        raise LoadError(f"Savant is set up for {SEASON} only, not {season}")
    days = [day_file(raw_dir, day) for day in season_days()]
    running = baserunning_file(raw_dir, season)
    if missing := [path for path in (running, *days) if not path.exists()]:
        raise LoadError(
            f"{len(missing)} Savant fielding files are missing, starting with {missing[0]}. "
            "Run `saber fetch --source savant_fielding` first"
        )
    with transaction(con):
        return {
            "savant_fielding": load_csv(
                con,
                days,
                "savant_fielding",
                season=season,
                computed={"game_date": "cast(parse_filename(filename, true) as date)"},
            ),
            "savant_baserunning": load_csv(con, [running], "savant_baserunning", season=season),
        }
