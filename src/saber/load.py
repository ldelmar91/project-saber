"""Load one day of cached MLB Stats API games into raw tables. Unused until live data.

The tables are defined in sql/raw_mlb/ and are not part of the warehouse.

Idempotent: loading a day deletes that day's rows and reinserts them in one transaction.
Days are keyed on completed_date, the day a game finished.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from saber.db import transaction

Row = dict[str, Any]

# Stats to load, by their name in the JSON. Column names are the snake_case version.
BATTING_STATS = (
    "gamesPlayed", "plateAppearances", "atBats", "runs", "hits", "doubles", "triples",
    "homeRuns", "totalBases", "rbi", "baseOnBalls", "intentionalWalks", "strikeOuts",
    "hitByPitch", "sacFlies", "sacBunts", "stolenBases", "caughtStealing", "groundIntoDoublePlay",
    "catchersInterference",
)  # fmt: skip
PITCHING_STATS = (
    "gamesPlayed", "gamesStarted", "gamesFinished", "completeGames", "shutouts", "wins", "losses",
    "saves", "saveOpportunities", "holds", "blownSaves", "outs", "battersFaced", "numberOfPitches",
    "strikes", "hits", "runs", "earnedRuns", "homeRuns", "baseOnBalls", "intentionalWalks",
    "strikeOuts", "hitBatsmen", "wildPitches", "balks", "inheritedRunners",
    "inheritedRunnersScored", "doubles", "triples", "sacBunts", "sacFlies", "stolenBases",
    "caughtStealing",
)  # fmt: skip


@dataclass(frozen=True)
class LoadResult:
    games: int
    batting_rows: int
    pitching_rows: int


def completed_games(schedule: dict[str, Any], day: date) -> list[dict[str, Any]]:
    """Return the schedule entries of games that finished on `day`.

    A suspended game is listed as final ("F") on both its start date and its resume date.
    Only the start-date listing has resumeGameDate, so skipping that one counts the
    game once, on the day it finished. (Contrast ingest.backfill.final_games, which counts
    the game on its officialDate.)
    """
    return [
        game
        for listing in schedule["dates"]
        if listing["date"] == day.isoformat()
        for game in listing["games"]
        if game["status"]["codedGameState"] == "F" and not game.get("resumeGameDate")
    ]


def load_day(con: duckdb.DuckDBPyConnection, raw_dir: Path, completed_date: date) -> LoadResult:
    """Replace every raw row for completed_date with what the cache holds for that day.

    Needs the tables from db.create_raw_tables(con, "raw_mlb"). Raises
    FileNotFoundError when a file is not cached and KeyError when an expected field is missing;
    the database is then unchanged.
    """
    schedule = _read_json(raw_dir / "schedule" / f"{completed_date.isoformat()}.json")
    tables: dict[str, list[Row]] = {
        "schedule_games": [],
        "boxscore_team": [],
        "boxscore_batting": [],
        "boxscore_pitching": [],
    }
    for game in completed_games(schedule, completed_date):
        boxscore = _read_json(raw_dir / "boxscore" / f"{game['gamePk']}.json")
        keys = {
            "completed_date": completed_date,
            "official_date": game["officialDate"],
            "game_pk": game["gamePk"],
        }
        tables["schedule_games"].append(keys | _game_row(game))
        for side in ("away", "home"):
            team = boxscore["teams"][side]
            tables["boxscore_team"].append(keys | _team_row(team, side))
            tables["boxscore_batting"] += [keys | row for row in _batting_rows(team)]
            tables["boxscore_pitching"] += [keys | row for row in _pitching_rows(team)]

    with transaction(con):
        for table, rows in tables.items():
            con.execute(f"delete from raw.{table} where completed_date = ?", [completed_date])
            _insert(con, table, rows)
    return LoadResult(
        games=len(tables["schedule_games"]),
        batting_rows=len(tables["boxscore_batting"]),
        pitching_rows=len(tables["boxscore_pitching"]),
    )


def _game_row(game: dict[str, Any]) -> Row:
    away, home = game["teams"]["away"], game["teams"]["home"]
    return {
        "game_date": game["gameDate"],
        "resumed_from_date": game.get("resumedFromDate"),
        "game_type": game["gameType"],
        "double_header": game["doubleHeader"],
        "game_number": game["gameNumber"],
        "day_night": game["dayNight"],
        "scheduled_innings": game["scheduledInnings"],
        "detailed_state": game["status"]["detailedState"],
        "venue_id": game["venue"]["id"],
        "venue_name": game["venue"]["name"],
        "away_team_id": away["team"]["id"],
        "home_team_id": home["team"]["id"],
        "away_score": away["score"],
        "home_score": home["score"],
    }


def _team_row(team: dict[str, Any], side: str) -> Row:
    info, batting = team["team"], team["teamStats"]["batting"]
    return {
        "team_id": info["id"],
        "side": side,
        "team_name": info["name"],
        "abbreviation": info["abbreviation"],
        "league_id": info["league"]["id"],
        "league_name": info["league"]["name"],
        "division_id": info["division"]["id"],
        "division_name": info["division"]["name"],
        "runs": batting["runs"],
        "hits": batting["hits"],
        "left_on_base": batting["leftOnBase"],
        "errors": team["teamStats"]["fielding"]["errors"],
    }


def _batting_rows(team: dict[str, Any]) -> list[Row]:
    return [
        _player_keys(team, player)
        | {
            "position": player.get("position", {}).get("abbreviation"),
            "batting_order": player.get("battingOrder"),
        }
        | _pick(player["stats"]["batting"], BATTING_STATS)
        for player in team["players"].values()
        if player["stats"]["batting"]  # empty for players who did not bat
    ]


def _pitching_rows(team: dict[str, Any]) -> list[Row]:
    return [
        _player_keys(team, player) | _pick(player["stats"]["pitching"], PITCHING_STATS)
        for player in team["players"].values()
        if player["stats"]["pitching"]  # empty for players who did not pitch
    ]


def _player_keys(team: dict[str, Any], player: dict[str, Any]) -> Row:
    return {
        "team_id": team["team"]["id"],
        "player_id": player["person"]["id"],
        "full_name": player["person"]["fullName"],
    }


def _pick(stats: dict[str, Any], names: tuple[str, ...]) -> Row:
    """Select the named stats, turning homeRuns into home_runs."""
    return {re.sub(r"([A-Z])", r"_\1", name).lower(): stats[name] for name in names}


def _insert(con: duckdb.DuckDBPyConnection, table: str, rows: list[Row]) -> None:
    """Insert all rows with one statement, which DuckDB runs much faster than one per row."""
    if not rows:
        return
    columns = list(rows[0])
    one_row = f"({', '.join('?' * len(columns))})"
    con.execute(
        f"insert into raw.{table} ({', '.join(columns)}) values {', '.join([one_row] * len(rows))}",
        [row[column] for row in rows for column in columns],
    )


def _read_json(path: Path) -> Any:
    return json.loads(path.read_bytes())
