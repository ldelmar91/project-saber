"""The dashboard's logic: which metric each view runs, and how its rows are shown.

The Streamlit page (app/dashboard.py) only draws widgets. Every number it shows comes from a
function in saber.metrics; nothing here queries a table, and nothing knows what "today" is:
the default season is the latest loaded one.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from saber import metrics
from saber.db import connect
from saber.metrics import Rows

BOARDS = ("Batting", "Pitching", "FanGraphs", "Savant")
BOARD_STATS = {
    "Batting": metrics.BATTING_LEADER_STATS,
    "Pitching": metrics.PITCHING_LEADER_STATS,
    "FanGraphs": metrics.ADVANCED_LEADER_STATS,
    "Savant": metrics.SAVANT_LEADER_STATS,
}


def connect_read_only(db_path: Path) -> duckdb.DuckDBPyConnection:
    """Open the database read-only, so the dashboard can never change it.

    Open one per request and close it: DuckDB lets a writer in only when no other process has
    the file open, so a long-lived connection would block `saber load`.
    """
    if not db_path.exists():
        raise FileNotFoundError(f"{db_path} does not exist; run `uv run saber load` first")
    return connect(db_path, read_only=True)


@dataclass(frozen=True)
class Period:
    """A whole season, or dates within one season (both ends included)."""

    season: int
    start_date: date | None = None
    end_date: date | None = None

    def __post_init__(self) -> None:
        if (self.start_date is None) != (self.end_date is None):
            raise ValueError("give both dates or neither")
        if self.start_date and self.end_date:
            if self.start_date > self.end_date:
                raise ValueError("the start date is after the end date")
            if {self.start_date.year, self.end_date.year} != {self.season}:
                raise ValueError(f"both dates must be in the {self.season} season")

    @property
    def by_dates(self) -> bool:
        return self.start_date is not None

    def describe(self) -> str:
        if self.start_date and self.end_date:
            start = f"{self.start_date:%b} {self.start_date.day}"
            end = f"{self.end_date:%b} {self.end_date.day}"
            return f"{start} to {end}, {self.season}"
        return f"{self.season} season"


def seasons(con: duckdb.DuckDBPyConnection) -> list[int]:
    """Seasons to offer, latest first; the first one is the default."""
    return metrics.loaded_seasons(con)


def season_dates(con: duckdb.DuckDBPyConnection, season: int) -> tuple[date, date]:
    """The first and last game dates of a season: the date pickers' limits."""
    return metrics.season_dates(con, season)


def standings(con: duckdb.DuckDBPyConnection, period: Period) -> Rows:
    """Standings for the period, sorted by league, division and games behind."""
    if period.start_date and period.end_date:
        start, end = period.start_date, period.end_date
    else:
        start, end = metrics.season_dates(con, period.season)
    return metrics.standings(con, start, end)


def leagues(board: str) -> tuple[str, ...]:
    """FanGraphs leaderboards are MLB-wide only (it combines a traded player's stints)."""
    return ("MLB",) if board == "FanGraphs" else metrics.LEAGUES


def has_dates(board: str) -> bool:
    """FanGraphs values are season totals only, so its leaderboard has no date range."""
    return board != "FanGraphs"


def leaders(
    con: duckdb.DuckDBPyConnection,
    board: str,
    period: Period,
    stat: str,
    *,
    league: str = "MLB",
    role: str = "batter",
    limit: int = 10,
) -> Rows:
    """Run the leaderboard for a board, stat and period. `role` is used by Savant only."""
    if board not in BOARD_STATS:
        raise ValueError(f"unknown board {board!r}; choose from {', '.join(BOARDS)}")
    if period.by_dates and not has_dates(board):
        raise ValueError(f"{board} leaderboards are for whole seasons only")
    start, end, season = period.start_date, period.end_date, period.season
    match board, period.by_dates:
        case "Batting", False:
            return metrics.batting_leaders(con, season, stat, league=league, limit=limit)
        case "Batting", True:
            return metrics.batting_leaders_by_dates(
                con, start, end, stat, league=league, limit=limit
            )
        case "Pitching", False:
            return metrics.pitching_leaders(con, season, stat, league=league, limit=limit)
        case "Pitching", True:
            return metrics.pitching_leaders_by_dates(
                con, start, end, stat, league=league, limit=limit
            )
        case "FanGraphs", _:
            return metrics.advanced_leaders(con, season, stat, limit=limit)
        case "Savant", False:
            return metrics.savant_leaders(con, season, stat, role=role, league=league, limit=limit)
        case _:
            return metrics.savant_leaders_by_dates(
                con, start, end, stat, role=role, league=league, limit=limit
            )


LINE_KINDS = ("Batting", "Pitching", "FanGraphs", "Savant batting", "Savant pitching")


def player_lines(con: duckdb.DuckDBPyConnection, period: Period) -> dict[str, Rows]:
    """Every player's lines for the period, by kind. FanGraphs is left out for date ranges."""
    start, end, season = period.start_date, period.end_date, period.season
    if start and end:
        return {
            "Batting": metrics.batting_lines_by_dates(con, start, end),
            "Pitching": metrics.pitching_lines_by_dates(con, start, end),
            "Savant batting": metrics.savant_lines_by_dates(con, start, end, role="batter"),
            "Savant pitching": metrics.savant_lines_by_dates(con, start, end, role="pitcher"),
        }
    return {
        "Batting": metrics.batting_season_lines(con, season, season),
        "Pitching": metrics.pitching_season_lines(con, season, season),
        "FanGraphs": metrics.advanced_season_lines(con, season, season),
        "Savant batting": metrics.savant_season_lines(con, season, season, role="batter"),
        "Savant pitching": metrics.savant_season_lines(con, season, season, role="pitcher"),
    }


def players(lines: dict[str, Rows]) -> list[tuple[str, str]]:
    """(player_id, label) for everyone with a line, sorted by name.

    The label is "Name (teams)". Players are told apart by ID, never by name, so a name two
    players share also shows the ID.
    """
    teams: dict[str, tuple[str, str]] = {}
    for rows in lines.values():
        for row in rows:
            teams.setdefault(
                row["player_id"], (row["player_name"] or row["player_id"], row["teams"])
            )
    name_counts: dict[str, int] = {}
    for name, _ in teams.values():
        name_counts[name] = name_counts.get(name, 0) + 1
    choices = []
    for player_id, (name, team_names) in teams.items():
        label = f"{name} ({team_names})" if team_names else name
        if name_counts[name] > 1:
            label += f" [{player_id}]"
        choices.append((player_id, label))
    return sorted(choices, key=lambda choice: choice[1].casefold())


def lines_for(lines: dict[str, Rows], player_id: str) -> dict[str, Rows]:
    """One player's lines, by kind, leaving out kinds where they have none."""
    found = {
        kind: [row for row in rows if row["player_id"] == player_id] for kind, rows in lines.items()
    }
    return {kind: rows for kind, rows in found.items() if rows}


# How each column is shown: its header and, for numbers, a printf-style format.
THREE_PLACES = "%.3f"
TWO_PLACES = "%.2f"
ONE_PLACE = "%.1f"
COLUMNS: dict[str, tuple[str, str | None]] = {
    "rank": ("Rank", None),
    "season": ("Season", "%d"),
    "player_name": ("Player", None),
    "team_name": ("Team", None),
    "teams": ("Teams", None),
    "league": ("League", None),
    "division": ("Division", None),
    "wins": ("W", None),
    "losses": ("L", None),
    "winning_percentage": ("Pct", THREE_PLACES),
    "games_behind": ("GB", ONE_PLACE),
    "last_10_wins": ("L10 W", None),
    "last_10_losses": ("L10 L", None),
    "streak": ("Streak", None),
    "games": ("G", None),
    "games_started": ("GS", None),
    "plate_appearances": ("PA", None),
    "qualifying_plate_appearances": ("PA to qualify", None),
    "at_bats": ("AB", None),
    "runs": ("R", None),
    "hits": ("H", None),
    "doubles": ("2B", None),
    "triples": ("3B", None),
    "home_runs": ("HR", None),
    "runs_batted_in": ("RBI", None),
    "stolen_bases": ("SB", None),
    "caught_stealing": ("CS", None),
    "walks": ("BB", None),
    "strikeouts": ("SO", None),
    "batting_average": ("AVG", THREE_PLACES),
    "on_base_percentage": ("OBP", THREE_PLACES),
    "slugging_percentage": ("SLG", THREE_PLACES),
    "on_base_plus_slugging": ("OPS", THREE_PLACES),
    "saves": ("SV", None),
    "innings_pitched": ("IP", None),
    "qualifying_outs": ("Outs to qualify", None),
    "hits_allowed": ("H", None),
    "runs_allowed": ("R", None),
    "earned_runs": ("ER", None),
    "home_runs_allowed": ("HR", None),
    "walks_allowed": ("BB", None),
    "pitcher_strikeouts": ("SO", None),
    "earned_run_average": ("ERA", TWO_PLACES),
    "whip": ("WHIP", TWO_PLACES),
    "batting_fwar": ("Batting fWAR", ONE_PLACE),
    "pitching_fwar": ("Pitching fWAR", ONE_PLACE),
    "fwar": ("fWAR", ONE_PLACE),
    "woba": ("wOBA", THREE_PLACES),
    "wrc_plus": ("wRC+", None),
    "fip": ("FIP", TWO_PLACES),
    "pitches": ("Pitches", None),
    "balls_in_play": ("Balls in play", None),
    "measured_balls_in_play": ("Measured", None),
    "hard_hit_balls": ("Hard hit", None),
    "xwoba": ("xwOBA", THREE_PLACES),
    "average_exit_velocity": ("Avg exit velo (mph)", ONE_PLACE),
    "hard_hit_rate": ("Hard-hit %", ONE_PLACE),
    "counts_source": ("Counts from", None),
    "source": ("Source", None),
}
# Kept in the rows but not shown: IDs, inputs to a formula, and what the page already says.
HIDDEN = {
    "player_id",
    "team_id",
    "stat",
    "role",
    "outs_pitched",
    "expected_woba_denominator",
}


@dataclass(frozen=True)
class Column:
    name: str
    header: str
    number_format: str | None


def _column(name: str) -> Column:
    header, number_format = COLUMNS.get(name, (name.replace("_", " ").capitalize(), None))
    return Column(name, header, number_format)


def columns(rows: Rows, stat: str | None = None, hide: tuple[str, ...] = ()) -> list[Column]:
    """The columns to show, in the rows' order, leaving out any that is empty in every row.

    A leaderboard (`stat` given) shows its stat's own column where `value` is, so the ranked
    number comes first and isn't shown twice.
    """
    if not rows:
        return []
    names = [name for name in rows[0] if name not in HIDDEN and name not in hide]
    names = [name for name in names if any(row[name] is not None for row in rows)]
    ranked_by_value = stat is not None and "value" in names
    shown = []
    for name in names:
        if ranked_by_value and name == stat:
            continue  # shown where `value` is
        if ranked_by_value and name == "value":
            column = _column(str(stat))
            if column.name not in names:  # no column of its own: show `value` under its header
                column = Column("value", column.header, column.number_format)
            shown.append(column)
        else:
            shown.append(_column(name))
    return shown


def stat_label(stat: str) -> str:
    """A stat's short name for a picker, such as "OPS" for on_base_plus_slugging."""
    return COLUMNS.get(stat, (stat, None))[0]


def describe_leaders(board: str, stat: str, league: str, role: str, period: Period) -> str:
    """A caption saying exactly what the leaderboard ranks."""
    who = {"Batting": "batters", "Pitching": "pitchers", "FanGraphs": "players"}.get(board)
    if who is None:
        who = "batters" if role == "batter" else "pitchers (allowed)"
    return f"{league} {who}, {stat_label(stat)}, {period.describe()}"


def _names(rows: Rows, column: str) -> list[str]:
    found: set[Any] = {row.get(column) for row in rows}
    return sorted(str(name) for name in found if name)


def sources(rows: Rows) -> str:
    """A caption naming the rows' sources: every answer names its source."""
    text = f"Source: {', '.join(_names(rows, 'source')) or 'none'}"
    if counts := _names(rows, "counts_source"):
        text += f"; PA and outs from {', '.join(counts)}"
    return text
