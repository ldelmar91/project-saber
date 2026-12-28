"""Tier 1 metrics: run the parameterized queries in sql/metrics/ and return their rows.

Definitions, formulas and sources are in context/metrics.md. Each function returns a list of
dicts, one per row, keyed by column name. Every row has a `source` naming where it came from.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import duckdb

from saber.config import SQL_DIR

METRICS_DIR = SQL_DIR / "metrics"

Rows = list[dict[str, Any]]


def run_metric(con: duckdb.DuckDBPyConnection, name: str, params: dict[str, Any]) -> Rows:
    """Run sql/metrics/NN_<name>.sql with named parameters ($name in the SQL)."""
    paths = list(METRICS_DIR.glob(f"[0-9][0-9]_{name}.sql"))
    if len(paths) != 1:
        raise ValueError(f"expected one metric file for {name!r}, found {len(paths)}")
    cursor = con.execute(paths[0].read_text(encoding="utf-8"), params)
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def latest_season(con: duckdb.DuckDBPyConnection) -> int:
    """Return the latest season with games loaded: what "this season" means."""
    season = con.execute("select max(season) from analytics.fct_games").fetchone()[0]
    if season is None:
        raise ValueError("no games are loaded; run `uv run saber load` first")
    return season


def season_dates(con: duckdb.DuckDBPyConnection, season: int) -> tuple[date, date]:
    """Return the first and last game dates of a loaded season."""
    first, last = con.execute(
        "select min(game_date), max(game_date) from analytics.fct_games where season = ?",
        [season],
    ).fetchone()
    if first is None:
        raise ValueError(f"no games are loaded for {season}")
    return first, last


def batting_season_lines(
    con: duckdb.DuckDBPyConnection, first_season: int, last_season: int, *, by_team: bool = False
) -> Rows:
    """Batting lines for whole seasons: one row per season and player (and team if by_team).

    Lahman for a season it fully covers, otherwise Retrosheet's game lines (`source` says which).
    """
    params = {"first_season": first_season, "last_season": last_season, "by_team": by_team}
    return run_metric(con, "batting_season_line", params)


def batting_lines_by_dates(
    con: duckdb.DuckDBPyConnection, start_date: date, end_date: date, *, by_team: bool = False
) -> Rows:
    """Batting lines between two dates, inclusive, from Retrosheet's game lines."""
    params = {"start_date": start_date, "end_date": end_date, "by_team": by_team}
    return run_metric(con, "batting_line_by_dates", params)


def pitching_season_lines(
    con: duckdb.DuckDBPyConnection, first_season: int, last_season: int, *, by_team: bool = False
) -> Rows:
    """Pitching lines for whole seasons: one row per season and player (and team if by_team).

    Lahman for a season it fully covers, otherwise Retrosheet's game lines (`source` says which).
    """
    params = {"first_season": first_season, "last_season": last_season, "by_team": by_team}
    return run_metric(con, "pitching_season_line", params)


def pitching_lines_by_dates(
    con: duckdb.DuckDBPyConnection, start_date: date, end_date: date, *, by_team: bool = False
) -> Rows:
    """Pitching lines between two dates, inclusive, from Retrosheet's game lines."""
    params = {"start_date": start_date, "end_date": end_date, "by_team": by_team}
    return run_metric(con, "pitching_line_by_dates", params)


def standings(con: duckdb.DuckDBPyConnection, start_date: date, end_date: date) -> Rows:
    """Standings between two dates in one season, with games behind, last 10 and streak.

    For a full season, pass season_dates(con, season).
    """
    if start_date.year != end_date.year:
        raise ValueError("standings cover one season: both dates must be in the same year")
    return run_metric(con, "standings", {"start_date": start_date, "end_date": end_date})
