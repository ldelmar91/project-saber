"""The agent's tools: seven Tier 1 tools over the tested metrics, and Tier 2 `run_sql`.

TOOLS holds each tool's name, description and JSON Schema in the shape the Claude API takes.
`call_tool` runs one by name and returns a JSON-safe dict; a bad argument raises ToolError with
a message the agent can act on. Every tool opens its own locked, read-only connection
(sql_guard.connect_readonly), so the agent never holds the database open between questions.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from saber import metrics
from saber.agent import sql_guard

MAX_TOOL_ROWS = 200


class ToolError(ValueError):
    """A tool call that can't be answered as asked; the message says why."""


# --- Periods ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Period:
    """A whole season, or a date range."""

    season: int | None = None
    start_date: date | None = None
    end_date: date | None = None

    @property
    def is_season(self) -> bool:
        return self.start_date is None

    def describe(self) -> dict[str, Any]:
        if self.is_season:
            return {"season": self.season}
        return {"start_date": self.start_date.isoformat(), "end_date": self.end_date.isoformat()}


def resolve_period(con: duckdb.DuckDBPyConnection, args: dict[str, Any]) -> Period:
    """A season (the latest loaded by default) or a start and end date, from tool arguments."""
    start, end = args.get("start_date"), args.get("end_date")
    if (start is None) != (end is None):
        raise ToolError("Give both start_date and end_date, or neither.")
    loaded = metrics.loaded_seasons(con)
    if start is not None:
        if args.get("season") is not None:
            raise ToolError("Give a season or a date range, not both.")
        start_date, end_date = parse_date(start), parse_date(end)
        if start_date > end_date:
            raise ToolError("start_date is after end_date.")
        if start_date.year not in loaded and end_date.year not in loaded:
            raise ToolError(f"No games are loaded for those dates. Loaded seasons: {loaded}.")
        return Period(start_date=start_date, end_date=end_date)
    season = args.get("season") or loaded[0]
    if season not in loaded:
        raise ToolError(f"{season} is not loaded. Loaded seasons: {loaded}.")
    return Period(season=season)


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ToolError(f"{value!r} is not a date; use YYYY-MM-DD.") from error


# --- Tier 1 tools -------------------------------------------------------------------------


def tool_seasons(con: duckdb.DuckDBPyConnection, args: dict[str, Any]) -> dict[str, Any]:
    """Which seasons are loaded, their first and last game dates, and who answers their totals."""
    rows = con.execute(
        "select g.season, min(g.game_date) as first_game, max(g.game_date) as last_game, "
        "any_value(s.season_totals_source) as season_totals_source "
        "from analytics.fct_games as g "
        "left join analytics.season_sources as s on s.season = g.season "
        "group by g.season order by g.season desc"
    ).fetchall()
    seasons = [
        {
            "season": season,
            "first_game": first.isoformat(),
            "last_game": last.isoformat(),
            "season_totals_source": source,
        }
        for season, first, last, source in rows
    ]
    return {"latest_season": seasons[0]["season"] if seasons else None, "seasons": seasons}


def tool_find_player(con: duckdb.DuckDBPyConnection, args: dict[str, Any]) -> dict[str, Any]:
    """Players whose name contains the text, ignoring case and accents, with their teams."""
    name = str(args.get("name", "")).strip()
    if len(name) < 2:
        raise ToolError("Give at least two letters of the player's name.")
    rows = con.execute(
        """
        with matches as (
            select player_id, player_name, bats, throws, debut_date
            from analytics.dim_players
            where contains(strip_accents(lower(player_name)), strip_accents(lower(?)))
        ),
        stints as (
            select player_id, season, team_id from analytics.fct_batting_season_totals
            union
            select player_id, season, team_id from analytics.fct_pitching_season_totals
        )
        select
            m.player_id, m.player_name, m.bats, m.throws, m.debut_date,
            string_agg(distinct s.season || ' ' || t.bbref_team_id, ', ') as seasons_and_teams
        from matches as m
        left join stints as s on s.player_id = m.player_id
        left join analytics.dim_teams as t on t.season = s.season and t.team_id = s.team_id
        group by all
        order by m.player_name, m.player_id
        limit 21
        """,
        [name],
    ).fetchall()
    players = [
        {
            "player_id": player_id,
            "player_name": player_name,
            "bats": bats,
            "throws": throws,
            "debut_date": debut.isoformat() if debut else None,
            "seasons_and_teams": teams,
        }
        for player_id, player_name, bats, throws, debut, teams in rows[:20]
    ]
    result: dict[str, Any] = {"matches": len(players), "players": players}
    if len(rows) > 20:
        result["note"] = "More than 20 players match; ask for a fuller name."
    if not players:
        result["note"] = "No player in the loaded seasons matches that name."
    return result


def tool_standings(con: duckdb.DuckDBPyConnection, args: dict[str, Any]) -> dict[str, Any]:
    """Standings for a season or as of a date range, by division, league or MLB."""
    period = resolve_period(con, args)
    group_by = args.get("group_by", "division")
    if period.is_season:
        start, end = metrics.season_dates(con, period.season)
    else:
        start, end = period.start_date, period.end_date
    try:
        rows = metrics.standings(con, start, end, group_by=group_by)
    except ValueError as error:
        raise ToolError(str(error)) from error
    period_shown = period.describe() | {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
    }
    return rows_result(rows, period=period_shown, group_by=group_by)


LEADER_STATS = {
    "batting": metrics.BATTING_LEADER_STATS,
    "pitching": metrics.PITCHING_LEADER_STATS,
    "advanced": metrics.ADVANCED_LEADER_STATS,
    "statcast": metrics.SAVANT_LEADER_STATS,
}


def tool_leaders(con: duckdb.DuckDBPyConnection, args: dict[str, Any]) -> dict[str, Any]:
    """A leaderboard for one stat over a season or dates; rate stats list qualified players."""
    category, stat = args["category"], args["stat"]
    if stat not in LEADER_STATS[category]:
        choices = ", ".join(LEADER_STATS[category])
        raise ToolError(f"{stat!r} is not a {category} leader stat; choose from {choices}.")
    period = resolve_period(con, args)
    league = args.get("league", "MLB")
    limit = int(args.get("limit", 10))
    role = args.get("role", "batter")
    if not 1 <= limit <= 50:
        raise ToolError("limit must be between 1 and 50.")
    try:
        if category == "advanced":
            if stat in metrics.FWAR_STATS and not period.is_season:
                raise ToolError(
                    "fWAR is imported for whole seasons only, so it can't be cut by date. "
                    "Ask for the season, or use another stat: pitcher_war for pitchers, wrc_plus "
                    "for batters."
                )
            if stat in metrics.FWAR_STATS and league != "MLB":
                raise ToolError(
                    "fWAR leaderboards are MLB-wide only. For pitchers, pitcher_war takes a league."
                )
            rows = (
                metrics.advanced_leaders(con, period.season, stat, league=league, limit=limit)
                if period.is_season
                else metrics.advanced_leaders_by_dates(
                    con, period.start_date, period.end_date, stat, league=league, limit=limit
                )
            )
        elif category == "statcast":
            rows = (
                metrics.savant_leaders(
                    con, period.season, stat, role=role, league=league, limit=limit
                )
                if period.is_season
                else metrics.savant_leaders_by_dates(
                    con,
                    period.start_date,
                    period.end_date,
                    stat,
                    role=role,
                    league=league,
                    limit=limit,
                )
            )
        else:
            by_season = {"batting": metrics.batting_leaders, "pitching": metrics.pitching_leaders}
            by_dates = {
                "batting": metrics.batting_leaders_by_dates,
                "pitching": metrics.pitching_leaders_by_dates,
            }
            rows = (
                by_season[category](con, period.season, stat, league=league, limit=limit)
                if period.is_season
                else by_dates[category](
                    con, period.start_date, period.end_date, stat, league=league, limit=limit
                )
            )
    except ToolError:
        raise
    except ValueError as error:
        raise ToolError(str(error)) from error
    extra = {"role": role} if category == "statcast" else {}
    return rows_result(
        rows, period=period.describe(), category=category, stat=stat, league=league, **extra
    )


def tool_player_lines(con: duckdb.DuckDBPyConnection, args: dict[str, Any]) -> dict[str, Any]:
    """Batting, pitching, advanced or Statcast lines for given players over a season or dates."""
    player_ids = list(dict.fromkeys(args["player_ids"]))
    if not 1 <= len(player_ids) <= 25:
        raise ToolError("Give between 1 and 25 player_ids (from find_player).")
    kind = args["kind"]
    by_team = bool(args.get("by_team", False))
    role = args.get("role", "batter")
    period = resolve_period(con, args)
    try:
        if kind == "advanced":
            rows = (
                metrics.advanced_season_lines(con, period.season, period.season, by_team=by_team)
                if period.is_season
                else metrics.advanced_lines_by_dates(
                    con, period.start_date, period.end_date, by_team=by_team
                )
            )
        elif kind == "statcast":
            rows = (
                metrics.savant_season_lines(
                    con, period.season, period.season, role=role, by_team=by_team
                )
                if period.is_season
                else metrics.savant_lines_by_dates(
                    con, period.start_date, period.end_date, role=role, by_team=by_team
                )
            )
        else:
            by_season = {
                "batting": metrics.batting_season_lines,
                "pitching": metrics.pitching_season_lines,
            }
            by_dates = {
                "batting": metrics.batting_lines_by_dates,
                "pitching": metrics.pitching_lines_by_dates,
            }
            rows = (
                by_season[kind](con, period.season, period.season, by_team=by_team)
                if period.is_season
                else by_dates[kind](con, period.start_date, period.end_date, by_team=by_team)
            )
    except ToolError:
        raise
    except ValueError as error:
        raise ToolError(str(error)) from error
    wanted = set(player_ids)
    rows = [row for row in rows if row["player_id"] in wanted]
    found = {row["player_id"] for row in rows}
    result = rows_result(rows, period=period.describe(), kind=kind)
    missing = [player_id for player_id in player_ids if player_id not in found]
    if missing:
        result["no_line_for"] = missing
    return result


def tool_team_lines(con: duckdb.DuckDBPyConnection, args: dict[str, Any]) -> dict[str, Any]:
    """Each team's season record, batting and pitching; optionally only some teams."""
    period = resolve_period(con, args)
    if not period.is_season:
        raise ToolError(
            "Team lines cover whole seasons. For a date range use standings for records, or "
            "run_sql on fct_team_game."
        )
    rows = metrics.team_season_lines(con, period.season, period.season)
    codes = {code.upper() for code in args.get("team_codes") or []}
    if codes:
        known = {row["team_code"] for row in rows}
        unknown = sorted(codes - known)
        if unknown:
            raise ToolError(f"Unknown team codes {unknown}; known codes: {sorted(known)}.")
        rows = [row for row in rows if row["team_code"] in codes]
    return rows_result(rows, period=period.describe())


def tool_player_roles(con: duckdb.DuckDBPyConnection, args: dict[str, Any]) -> dict[str, Any]:
    """Whether players were batters, pitchers or two-way players in a season (MLB's rule)."""
    period = resolve_period(con, args)
    if not period.is_season:
        raise ToolError("Roles are judged on whole seasons; give a season.")
    rows = metrics.player_roles(con, period.season)
    player_ids = set(args.get("player_ids") or [])
    if player_ids:
        rows = [row for row in rows if row["player_id"] in player_ids]
    else:
        rows = [row for row in rows if row["role"] == "two_way"]
    return rows_result(rows, period=period.describe())


def tool_run_sql(con: duckdb.DuckDBPyConnection, args: dict[str, Any]) -> dict[str, Any]:
    """Tier 2: one SELECT on analytics tables, checked by sql_guard."""
    try:
        result = sql_guard.run_sql(con, str(args.get("query", "")))
    except sql_guard.QueryRejected as error:
        raise ToolError(str(error)) from error
    return result.as_dict() | {"sql": result.sql}


def rows_result(rows: metrics.Rows, **about: Any) -> dict[str, Any]:
    """Metric rows as a JSON-safe tool result, with what was asked and at most MAX_TOOL_ROWS."""
    result = {key: value for key, value in about.items() if value is not None}
    result["row_count"] = len(rows)
    result["rows"] = [sql_guard.json_safe(row) for row in rows[:MAX_TOOL_ROWS]]
    if len(rows) > MAX_TOOL_ROWS:
        result["note"] = f"Only the first {MAX_TOOL_ROWS} rows are shown."
    return result


# --- Definitions for the Claude API -------------------------------------------------------

PERIOD_PROPERTIES = {
    "season": {
        "type": "integer",
        "description": "A loaded season. Leave out for the latest season loaded. Give a "
        "season or start_date and end_date, never both: dates already fix the season.",
    },
    "start_date": {"type": "string", "description": "First date, YYYY-MM-DD, inclusive."},
    "end_date": {"type": "string", "description": "Last date, YYYY-MM-DD, inclusive."},
}
LEAGUE = {"type": "string", "enum": list(metrics.LEAGUES), "description": "Default MLB."}
ROLE = {
    "type": "string",
    "enum": list(metrics.ROLES),
    "description": "Statcast only: a batter's own contact, or what a pitcher allowed. "
    "Default batter.",
}


def schema(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": required or [],
        "additionalProperties": False,
    }


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    run: Callable[[duckdb.DuckDBPyConnection, dict[str, Any]], dict[str, Any]]

    def definition(self) -> dict[str, Any]:
        """The tool as the Claude API's `tools` list takes it."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


TOOLS: list[Tool] = [
    Tool(
        "seasons",
        "Which seasons are loaded, each one's first and last game date, and which source "
        "answers its season totals. 'This season' means latest_season.",
        schema({}),
        tool_seasons,
    ),
    Tool(
        "find_player",
        "Find players by name (any part, case and accents ignored). Returns each match's "
        "player_id, which every other tool and SQL query needs, with the seasons and teams "
        "(short codes) they played for. If several players match, ask the user which one.",
        schema({"name": {"type": "string", "description": "All or part of the name."}}, ["name"]),
        tool_find_player,
    ),
    Tool(
        "standings",
        "Standings for a whole season, or as of a date range: W, L, Pct, games behind, runs "
        "scored and allowed, last 10, streak, and the wild-card race. Source: Retrosheet.",
        schema(
            PERIOD_PROPERTIES
            | {
                "group_by": {
                    "type": "string",
                    "enum": list(metrics.STANDINGS_GROUPS),
                    "description": "Who games behind is measured from. Default division; "
                    "league shows the wild-card race.",
                }
            }
        ),
        tool_standings,
    ),
    Tool(
        "leaders",
        "A leaderboard for one stat over a season or a date range, ties included. Rate stats "
        "list only qualified players (metrics.md). Stats by category: "
        + "; ".join(f"{category}: {', '.join(stats)}" for category, stats in LEADER_STATS.items())
        + ". In advanced, fip and pitcher_* are for pitchers and the rest for batters; the fwar "
        "stats are whole seasons and MLB-wide only, and pitcher_war is a pitcher's WAR for any "
        "period or league. statcast takes a role.",
        schema(
            PERIOD_PROPERTIES
            | {
                "category": {"type": "string", "enum": list(LEADER_STATS)},
                "stat": {"type": "string", "description": "A stat from the category's list."},
                "league": LEAGUE,
                "role": ROLE,
                "limit": {"type": "integer", "description": "How many, 1 to 50. Default 10."},
            },
            ["category", "stat"],
        ),
        tool_leaders,
    ),
    Tool(
        "player_lines",
        "Stat lines for up to 25 players (player_ids from find_player) over a season or a date "
        "range. kind: batting or pitching (counts and rates), advanced (fWAR, for whole seasons "
        "only; wOBA, wRC+, ISO, BABIP, BB%, K%, BB/K, WPA; for pitchers pitcher_war (any "
        "dates), FIP, BABIP, BB%, K% and WPA) or statcast (xwOBA, exit velocity, hard-hit rate). "
        "by_team splits a traded player's line by team.",
        schema(
            PERIOD_PROPERTIES
            | {
                "player_ids": {"type": "array", "items": {"type": "string"}},
                "kind": {
                    "type": "string",
                    "enum": ["batting", "pitching", "advanced", "statcast"],
                },
                "by_team": {"type": "boolean", "description": "Default false."},
                "role": ROLE,
            },
            ["player_ids", "kind"],
        ),
        tool_player_lines,
    ),
    Tool(
        "team_lines",
        "Each team's whole-season record, runs, batting and pitching (AVG, OBP, SLG, OPS, ERA, "
        "WHIP and counts). Season only; for dates use standings or run_sql.",
        schema(
            {
                "season": PERIOD_PROPERTIES["season"],
                "team_codes": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Short codes such as SEA or NYY. Leave out for every team.",
                },
            }
        ),
        tool_team_lines,
    ),
    Tool(
        "player_roles",
        "Whether players were batters, pitchers or two-way players in a season, by MLB's "
        "two-way rule. With no player_ids, lists the two-way players.",
        schema(
            {
                "season": PERIOD_PROPERTIES["season"],
                "player_ids": {"type": "array", "items": {"type": "string"}},
            }
        ),
        tool_player_roles,
    ),
    Tool(
        "run_sql",
        "Run one read-only SELECT against analytics.* tables (context/schema.md) when no other "
        "tool answers the question. Name every table as analytics.<table>. No other schemas, "
        "table functions, DESCRIBE or SHOW. At most 200 rows; aggregate in SQL. Stopped after "
        "10 seconds.",
        schema({"query": {"type": "string", "description": "One SELECT statement."}}, ["query"]),
        tool_run_sql,
    ),
]
TOOLS_BY_NAME = {tool.name: tool for tool in TOOLS}


def definitions() -> list[dict[str, Any]]:
    """Every tool's definition, in a fixed order so the prompt cache stays valid."""
    return [tool.definition() for tool in TOOLS]


def call_tool(db_path: Path | str, name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Run one tool on its own locked, read-only connection. Raises ToolError on bad input."""
    tool = TOOLS_BY_NAME.get(name)
    if tool is None:
        raise ToolError(f"There is no tool called {name!r}.")
    unknown = set(args) - set(tool.input_schema["properties"])
    if unknown:
        raise ToolError(f"{name} doesn't take {sorted(unknown)}.")
    missing = [key for key in tool.input_schema["required"] if key not in args]
    if missing:
        raise ToolError(f"{name} needs {missing}.")
    for key, spec in tool.input_schema["properties"].items():
        if key in args and "enum" in spec and args[key] not in spec["enum"]:
            raise ToolError(f"{key} must be one of {spec['enum']}.")
    with sql_guard.connect_readonly(db_path) as con:
        return tool.run(con, args)
