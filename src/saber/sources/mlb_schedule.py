"""The cached MLB schedule: matches MLB's game IDs to Retrosheet's. Never a source of stats."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from saber.config import REFERENCE_DIR
from saber.db import transaction
from saber.ingest.backfill import final_games
from saber.raw_load import LoadError, load_csv

COLUMNS = (
    "season", "game_pk", "official_date", "game_number",
    "home_team_id", "away_team_id", "home_score", "away_score",
)  # fmt: skip


def cached_days(raw_dir: Path, season: int) -> list[Path]:
    """Return the season's cached schedule files, one per day."""
    return sorted((raw_dir / "schedule").glob(f"{season}-??-??.json"))


def load(con: duckdb.DuckDBPyConnection, raw_dir: Path, season: int) -> dict[str, int]:
    """Replace one season of schedule games and the team ID list, and return the rows loaded.

    Reads only cached files and never makes a request. Needs the tables from
    db.create_raw_tables. Raises LoadError when no day is cached, no game is finished, or a file
    doesn't have the expected fields.
    """
    folder = raw_dir / "schedule"
    paths = cached_days(raw_dir, season)
    if not paths:
        raise LoadError(f"{folder} has no {season} files. The MLB schedule has to be cached first")
    rows = [row for path in paths for row in _read_day(path, season)]
    if not rows:
        raise LoadError(f"{folder} has no finished {season} games")
    with transaction(con):
        teams = load_teams(con)
        con.execute("delete from raw.mlb_schedule_games where season = ?", [season])
        marks = ", ".join("?" for _ in COLUMNS)
        con.executemany(
            f"insert into raw.mlb_schedule_games ({', '.join(COLUMNS)}) values ({marks})", rows
        )
    return {"mlb_teams": teams, "mlb_schedule_games": len(rows)}


def load_teams(con: duckdb.DuckDBPyConnection) -> int:
    """Replace the two hand-made team lists, and return the franchises. Run it in a transaction."""
    load_csv(con, [REFERENCE_DIR / "mlb_team_codes.csv"], "mlb_team_codes")
    return load_csv(con, [REFERENCE_DIR / "mlb_teams.csv"], "mlb_teams")


def _read_day(path: Path, season: int) -> list[tuple[Any, ...]]:
    """Return one row per game that counts on the day the file is named after."""
    try:
        games = final_games(json.loads(path.read_bytes()), date.fromisoformat(path.stem))
        return [
            (
                season,
                game["gamePk"],
                game["officialDate"],
                game["gameNumber"],
                game["teams"]["home"]["team"]["id"],
                game["teams"]["away"]["team"]["id"],
                game["teams"]["home"].get("score"),
                game["teams"]["away"].get("score"),
            )
            for game in games
        ]
    except (ValueError, KeyError, TypeError) as exc:
        raise LoadError(f"{path} is not a schedule file we can read ({exc!r})") from exc
