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


def loaded_seasons(con: duckdb.DuckDBPyConnection) -> list[int]:
    """Return every season with games loaded, latest first."""
    rows = con.execute(
        "select distinct season from analytics.fct_games order by season desc"
    ).fetchall()
    if not rows:
        raise ValueError("no games are loaded; run `uv run saber load` first")
    return [season for (season,) in rows]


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


STANDINGS_GROUPS = ("division", "league", "mlb")


def standings(
    con: duckdb.DuckDBPyConnection,
    start_date: date,
    end_date: date,
    *,
    group_by: str = "division",
) -> Rows:
    """Standings between two dates in one season, with games behind, last 10 and streak.

    group_by sets who games behind is measured from: the division, league or MLB leader. Every
    row also carries the wild-card race. For a full season, pass season_dates(con, season).
    """
    if start_date.year != end_date.year:
        raise ValueError("standings cover one season: both dates must be in the same year")
    if group_by not in STANDINGS_GROUPS:
        choices = ", ".join(STANDINGS_GROUPS)
        raise ValueError(f"unknown standings group {group_by!r}; choose from {choices}")
    params = {"start_date": start_date, "end_date": end_date, "group_by": group_by}
    return run_metric(con, "standings", params)


def team_season_lines(con: duckdb.DuckDBPyConnection, first_season: int, last_season: int) -> Rows:
    """Each team's record, batting and pitching for whole seasons (source per season_sources)."""
    params = {"first_season": first_season, "last_season": last_season}
    return run_metric(con, "team_season_line", params)


BATTING_LEADER_STATS = (
    "batting_average",
    "on_base_percentage",
    "slugging_percentage",
    "on_base_plus_slugging",
    "home_runs",
    "runs_batted_in",
    "stolen_bases",
)
PITCHING_LEADER_STATS = (
    "earned_run_average",
    "whip",
    "pitcher_strikeouts",
    "wins",
    "saves",
    "innings_pitched",
)
LEAGUES = ("MLB", "AL", "NL")


def _leader_params(stat: str, stats: tuple[str, ...], league: str, limit: int) -> dict[str, Any]:
    if stat not in stats:
        raise ValueError(f"unknown stat {stat!r}; choose from {', '.join(stats)}")
    if league not in LEAGUES:
        raise ValueError(f"unknown league {league!r}; choose from {', '.join(LEAGUES)}")
    if limit < 1:
        raise ValueError("limit must be at least 1")
    return {"stat": stat, "league": league, "limit": limit}


def batting_leaders(
    con: duckdb.DuckDBPyConnection, season: int, stat: str, *, league: str = "MLB", limit: int = 10
) -> Rows:
    """The top batters in a season for one stat, ties included; rate stats need qualifying."""
    params = _leader_params(stat, BATTING_LEADER_STATS, league, limit) | {"season": season}
    return run_metric(con, "batting_leaders", params)


def batting_leaders_by_dates(
    con: duckdb.DuckDBPyConnection,
    start_date: date,
    end_date: date,
    stat: str,
    *,
    league: str = "MLB",
    limit: int = 10,
) -> Rows:
    """The top batters between two dates, inclusive, from Retrosheet's game lines."""
    params = _leader_params(stat, BATTING_LEADER_STATS, league, limit)
    params |= {"start_date": start_date, "end_date": end_date}
    return run_metric(con, "batting_leaders_by_dates", params)


def pitching_leaders(
    con: duckdb.DuckDBPyConnection, season: int, stat: str, *, league: str = "MLB", limit: int = 10
) -> Rows:
    """The top pitchers in a season for one stat, ties included; ERA and WHIP need qualifying."""
    params = _leader_params(stat, PITCHING_LEADER_STATS, league, limit) | {"season": season}
    return run_metric(con, "pitching_leaders", params)


def pitching_leaders_by_dates(
    con: duckdb.DuckDBPyConnection,
    start_date: date,
    end_date: date,
    stat: str,
    *,
    league: str = "MLB",
    limit: int = 10,
) -> Rows:
    """The top pitchers between two dates, inclusive, from Retrosheet's game lines."""
    params = _leader_params(stat, PITCHING_LEADER_STATS, league, limit)
    params |= {"start_date": start_date, "end_date": end_date}
    return run_metric(con, "pitching_leaders_by_dates", params)


FWAR_STATS = ("fwar", "batting_fwar")  # FanGraphs: whole seasons, MLB-wide
CALCULATED_LEADER_STATS = (  # pitching stats are fip and pitcher_*; the rest are batting
    "woba",
    "wrc_plus",
    "isolated_power",
    "babip",
    "walk_rate",
    "strikeout_rate",
    "walks_per_strikeout",
    "wpa",
    "pitcher_war",
    "fip",
    "pitcher_babip",
    "pitcher_walk_rate",
    "pitcher_strikeout_rate",
    "pitcher_wpa",
)
ADVANCED_LEADER_STATS = FWAR_STATS + CALCULATED_LEADER_STATS
SAVANT_LEADER_STATS = ("xwoba", "average_exit_velocity", "hard_hit_rate")
ROLES = ("batter", "pitcher")


def _check_role(role: str) -> dict[str, Any]:
    if role not in ROLES:
        raise ValueError(f"unknown role {role!r}; choose from {', '.join(ROLES)}")
    return {"role": role}


def advanced_season_lines(
    con: duckdb.DuckDBPyConnection, first_season: int, last_season: int, *, by_team: bool = False
) -> Rows:
    """FanGraphs' fWAR and the advanced stats Saber calculates, for whole seasons.

    One row per season and player, batting and pitching together. With by_team, one per team too:
    then only players with one team have fWAR, because FanGraphs combines a traded player's teams.
    A pitcher's own WAR is Saber's (pitcher_war); fwar is the FanGraphs total.
    """
    params = {"first_season": first_season, "last_season": last_season, "by_team": by_team}
    return run_metric(con, "advanced_season_line", params)


def advanced_lines_by_dates(
    con: duckdb.DuckDBPyConnection, start_date: date, end_date: date, *, by_team: bool = False
) -> Rows:
    """Saber's advanced stats between two dates, inclusive: pitcher_war, but no fWAR."""
    params = {"start_date": start_date, "end_date": end_date, "by_team": by_team}
    return run_metric(con, "advanced_line_by_dates", params)


def advanced_leaders(
    con: duckdb.DuckDBPyConnection, season: int, stat: str, *, league: str = "MLB", limit: int = 10
) -> Rows:
    """The top players in a season for fWAR or one calculated advanced stat, ties included.

    fWAR (total or batting), pitcher_war and WPA have no minimum; fWAR is MLB-wide only. The other
    stats need qualified batters or pitchers.
    """
    params = _leader_params(stat, ADVANCED_LEADER_STATS, league, limit) | {"season": season}
    if stat in FWAR_STATS and league != "MLB":
        raise ValueError("fWAR is MLB-wide only: FanGraphs combines a traded player's teams")
    return run_metric(con, "advanced_leaders", params)


def advanced_leaders_by_dates(
    con: duckdb.DuckDBPyConnection,
    start_date: date,
    end_date: date,
    stat: str,
    *,
    league: str = "MLB",
    limit: int = 10,
) -> Rows:
    """The top players between two dates, inclusive, for one calculated stat.

    All but pitcher_war and WPA, which are totals, need qualified batters or pitchers.
    """
    if stat in FWAR_STATS:
        raise ValueError("fWAR is imported for whole seasons only, not date ranges")
    params = _leader_params(stat, CALCULATED_LEADER_STATS, league, limit)
    params |= {"start_date": start_date, "end_date": end_date}
    return run_metric(con, "advanced_leaders_by_dates", params)


def savant_season_lines(
    con: duckdb.DuckDBPyConnection,
    first_season: int,
    last_season: int,
    *,
    role: str = "batter",
    by_team: bool = False,
) -> Rows:
    """Statcast xwOBA, average exit velocity and hard-hit rate for whole seasons.

    role="batter" for a batter's own contact, role="pitcher" for what a pitcher allowed. With
    by_team, one row per player and team (the batting team, or the pitcher's own team).
    """
    params = {"first_season": first_season, "last_season": last_season, "by_team": by_team}
    params |= _check_role(role)
    return run_metric(con, "savant_season_line", params)


def savant_lines_by_dates(
    con: duckdb.DuckDBPyConnection,
    start_date: date,
    end_date: date,
    *,
    role: str = "batter",
    by_team: bool = False,
) -> Rows:
    """Statcast xwOBA, average exit velocity and hard-hit rate between two dates, inclusive."""
    params = {"start_date": start_date, "end_date": end_date, "by_team": by_team}
    params |= _check_role(role)
    return run_metric(con, "savant_line_by_dates", params)


def savant_leaders(
    con: duckdb.DuckDBPyConnection,
    season: int,
    stat: str,
    *,
    role: str = "batter",
    league: str = "MLB",
    limit: int = 10,
) -> Rows:
    """The top qualified batters (highest first) or pitchers (lowest allowed) for a Savant stat."""
    params = _leader_params(stat, SAVANT_LEADER_STATS, league, limit) | _check_role(role)
    return run_metric(con, "savant_leaders", params | {"season": season})


def savant_leaders_by_dates(
    con: duckdb.DuckDBPyConnection,
    start_date: date,
    end_date: date,
    stat: str,
    *,
    role: str = "batter",
    league: str = "MLB",
    limit: int = 10,
) -> Rows:
    """The top qualified players for a Savant stat between two dates, inclusive."""
    params = _leader_params(stat, SAVANT_LEADER_STATS, league, limit) | _check_role(role)
    params |= {"start_date": start_date, "end_date": end_date}
    return run_metric(con, "savant_leaders_by_dates", params)


def player_roles(con: duckdb.DuckDBPyConnection, season: int) -> Rows:
    """Each player's role in a season: two_way (MLB's rule), pitcher or batter.

    It decides which of a player's lines come first; it is not a stat. Always the whole season.
    """
    return run_metric(con, "player_roles", {"season": season})


def team_qualifiers(con: duckdb.DuckDBPyConnection, start_date: date, end_date: date) -> Rows:
    """Each team's games between two dates, with the PA and outs a player needs to qualify."""
    params = {"start_date": start_date, "end_date": end_date}
    return run_metric(con, "team_qualifiers", params)


def all_star_break(con: duckdb.DuckDBPyConnection, season: int) -> tuple[date, date] | None:
    """The last game date before the All-Star break and the first one after it, or None.

    The loaded data doesn't mark the break, so it's the longest run of days without a game
    that starts in July (at least two empty days; the break has three or four).
    """
    row = con.execute(
        """
        with dates as (
            select distinct game_date from analytics.fct_games where season = ?
        ),
        gaps as (
            select game_date as before, lead(game_date) over (order by game_date) as after
            from dates
        )
        select before, after
        from gaps
        where month(before) = 7 and after - before >= 3
        order by after - before desc, before
        limit 1
        """,
        [season],
    ).fetchone()
    return (row[0], row[1]) if row else None
