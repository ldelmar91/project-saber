"""The dashboard's logic: which metric each view runs, and how its rows are shown.

The Streamlit page (app/dashboard.py) only draws widgets. Every number it shows comes from a
function in saber.metrics; nothing here queries a table or works out a stat, and nothing knows
what "today" is: the default season is the latest loaded one. This module only picks the
metric, filters and orders its rows, and formats values for display.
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

SIDES = ("Batting", "Pitching")
CATEGORIES = ("Standard", "Advanced", "Statcast")
ROLE_OF_SIDE = {"Batting": "batter", "Pitching": "pitcher"}

# The stats each leaderboard offers, by side and category; the first is the default.
LEADER_STATS: dict[tuple[str, str], tuple[str, ...]] = {
    ("Batting", "Standard"): (
        "home_runs",
        *(s for s in metrics.BATTING_LEADER_STATS if s != "home_runs"),
    ),
    ("Pitching", "Standard"): (
        "earned_run_average",
        *(s for s in metrics.PITCHING_LEADER_STATS if s != "earned_run_average"),
    ),
    ("Batting", "Advanced"): ("batting_fwar", "woba", "wrc_plus"),
    ("Pitching", "Advanced"): ("pitching_fwar", "fip"),
    ("Batting", "Statcast"): metrics.SAVANT_LEADER_STATS,
    ("Pitching", "Statcast"): metrics.SAVANT_LEADER_STATS,
}

# Columns that belong to one side of a FanGraphs line, for tables of only that side.
ADVANCED_COLUMNS = {
    "Batting": ("batting_fwar", "woba", "wrc_plus", "plate_appearances"),
    "Pitching": ("pitching_fwar", "fip", "outs_pitched"),
}


def connect_read_only(db_path: Path) -> duckdb.DuckDBPyConnection:
    """Open the database read-only, so the dashboard can never change it.

    Open one per request and close it: DuckDB lets a writer in only when no other process has
    the file open, so a long-lived connection would block `saber load`.
    """
    if not db_path.exists():
        raise FileNotFoundError(f"{db_path} does not exist; run `uv run saber load` first")
    return connect(db_path, read_only=True)


# ---- Periods ------------------------------------------------------------------------------

PERIOD_KINDS = ("Whole season", "Season as of", "Date range")


@dataclass(frozen=True)
class Period:
    """A whole season, the season up to a date, or dates within one season (ends included)."""

    season: int
    start_date: date | None = None
    end_date: date | None = None
    as_of: bool = False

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
        if not (self.start_date and self.end_date):
            return f"{self.season} season"
        end = f"{self.end_date:%b} {self.end_date.day}"
        if self.as_of:
            return f"{self.season} season through {end}"
        return f"{self.start_date:%b} {self.start_date.day} to {end}, {self.season}"


def make_period(kind: str, season: int, first: date, last: date, start: date, end: date) -> Period:
    """The Period a choice in the period bar means. `first` is the season's first game date."""
    if kind == "Whole season":
        return Period(season)
    if kind == "Season as of":
        return Period(season, first, end, as_of=True)
    return Period(season, start, end)


def seasons(con: duckdb.DuckDBPyConnection) -> list[int]:
    """Seasons to offer, latest first; the first one is the default."""
    return metrics.loaded_seasons(con)


def season_dates(con: duckdb.DuckDBPyConnection, season: int) -> tuple[date, date]:
    """The first and last game dates of a season: the date pickers' limits."""
    return metrics.season_dates(con, season)


def has_dates(category: str) -> bool:
    """FanGraphs (Advanced) values are season totals only, so they have no date range."""
    return category != "Advanced"


# ---- Standings ----------------------------------------------------------------------------


def standings(con: duckdb.DuckDBPyConnection, period: Period, group_by: str = "division") -> Rows:
    """Standings for the period, with games behind measured from the group's leader."""
    if period.start_date and period.end_date:
        start, end = period.start_date, period.end_date
    else:
        start, end = metrics.season_dates(con, period.season)
    return metrics.standings(con, start, end, group_by=group_by)


def wild_card_order(rows: Rows) -> Rows:
    """A league's teams as MLB.com lists them: division leaders, then the wild-card race."""
    leaders = [row for row in rows if row["is_division_leader"]]
    race = sorted(
        (row for row in rows if not row["is_division_leader"]),
        key=lambda row: (row["wild_card_rank"], row["team_name"] or ""),
    )
    return leaders + race


def teams(standings_rows: Rows) -> list[tuple[str, str]]:
    """(team_id, team_name) for the team picker, sorted by name."""
    return sorted(
        ((row["team_id"], row["team_name"] or row["team_id"]) for row in standings_rows),
        key=lambda team: team[1],
    )


# ---- Leaderboards -------------------------------------------------------------------------


def leaders(
    con: duckdb.DuckDBPyConnection,
    side: str,
    category: str,
    period: Period,
    stat: str,
    *,
    league: str = "MLB",
    limit: int = 10,
) -> Rows:
    """Run the leaderboard for a side (Batting or Pitching), category, stat and period."""
    if (side, category) not in LEADER_STATS:
        raise ValueError(f"unknown leaderboard {side} {category}")
    if period.by_dates and not has_dates(category):
        raise ValueError("Advanced (FanGraphs) values are for whole seasons only")
    start, end, season = period.start_date, period.end_date, period.season
    role = ROLE_OF_SIDE[side]
    match side, category, period.by_dates:
        case "Batting", "Standard", False:
            return metrics.batting_leaders(con, season, stat, league=league, limit=limit)
        case "Batting", "Standard", True:
            return metrics.batting_leaders_by_dates(
                con, start, end, stat, league=league, limit=limit
            )
        case "Pitching", "Standard", False:
            return metrics.pitching_leaders(con, season, stat, league=league, limit=limit)
        case "Pitching", "Standard", True:
            return metrics.pitching_leaders_by_dates(
                con, start, end, stat, league=league, limit=limit
            )
        case _, "Advanced", _:
            return metrics.advanced_leaders(con, season, stat, limit=limit)
        case _, "Statcast", False:
            return metrics.savant_leaders(con, season, stat, role=role, league=league, limit=limit)
        case _:
            return metrics.savant_leaders_by_dates(
                con, start, end, stat, role=role, league=league, limit=limit
            )


TOP_CHOICES = (5, 10, 25, 50, 100)  # how many leaders to show; 10 by default


def leagues(category: str) -> tuple[str, ...]:
    """FanGraphs (Advanced) leaderboards are MLB-wide only: it combines a traded player's stints."""
    return ("MLB",) if category == "Advanced" else metrics.LEAGUES


# ---- Player and team lines ----------------------------------------------------------------


def lines(
    con: duckdb.DuckDBPyConnection, period: Period, *, by_team: bool = False
) -> dict[tuple[str, str], Rows]:
    """Every player's lines for the period, by (side, category).

    Advanced is left out for date ranges, and is never split by team (FanGraphs can't be).
    """
    start, end, season = period.start_date, period.end_date, period.season
    if start and end:
        return {
            ("Batting", "Standard"): metrics.batting_lines_by_dates(
                con, start, end, by_team=by_team
            ),
            ("Pitching", "Standard"): metrics.pitching_lines_by_dates(
                con, start, end, by_team=by_team
            ),
            ("Batting", "Statcast"): metrics.savant_lines_by_dates(
                con, start, end, role="batter", by_team=by_team
            ),
            ("Pitching", "Statcast"): metrics.savant_lines_by_dates(
                con, start, end, role="pitcher", by_team=by_team
            ),
        }
    advanced = metrics.advanced_season_lines(con, season, season)
    return {
        ("Batting", "Standard"): metrics.batting_season_lines(con, season, season, by_team=by_team),
        ("Pitching", "Standard"): metrics.pitching_season_lines(
            con, season, season, by_team=by_team
        ),
        ("Batting", "Advanced"): advanced,
        ("Pitching", "Advanced"): advanced,
        ("Batting", "Statcast"): metrics.savant_season_lines(
            con, season, season, role="batter", by_team=by_team
        ),
        ("Pitching", "Statcast"): metrics.savant_season_lines(
            con, season, season, role="pitcher", by_team=by_team
        ),
    }


def player_lines(con: duckdb.DuckDBPyConnection, period: Period) -> dict[tuple[str, str], Rows]:
    """Every player's lines for the period (see lines)."""
    return lines(con, period)


def team_lines(con: duckdb.DuckDBPyConnection, period: Period) -> dict[tuple[str, str], Rows]:
    """Every player's lines for the period, split by team (see lines)."""
    return lines(con, period, by_team=True)


def roles(con: duckdb.DuckDBPyConnection, season: int) -> dict[str, str]:
    """player_id -> two_way, pitcher or batter, judged on the whole season (MLB's rule)."""
    return {row["player_id"]: row["role"] for row in metrics.player_roles(con, season)}


def side_rows(rows: Rows, side: str, category: str) -> Rows:
    """Keep only rows that belong to a side: batters who batted, pitchers who pitched.

    A FanGraphs line covers both sides, so an Advanced table keeps rows with a value there.
    """
    if category == "Advanced":
        main = ADVANCED_COLUMNS[side][0]
        return [row for row in rows if row.get(main) is not None]
    if category == "Statcast":
        return [row for row in rows if row.get("pitches")]
    if side == "Batting":
        return [row for row in rows if row.get("plate_appearances")]
    return [row for row in rows if row.get("outs_pitched") or row.get("games")]


def for_team(
    team_lines_by_kind: dict[tuple[str, str], Rows], team_id: str, side: str, category: str
) -> Rows:
    """Every player who appeared for a team on one side, busiest first.

    Advanced rows can't be split by team, so they are the full-season FanGraphs rows of the
    players who appeared for the team; a traded player's row covers all his teams.
    """
    standard = side_rows(team_lines_by_kind[(side, "Standard")], side, "Standard")
    on_team = [row for row in standard if row["team_id"] == team_id]
    if category == "Standard":
        rows = on_team
    elif category == "Statcast":
        all_rows = team_lines_by_kind[(side, "Statcast")]
        rows = [row for row in side_rows(all_rows, side, category) if row["team_id"] == team_id]
    else:
        ids = {row["player_id"] for row in on_team}
        all_rows = side_rows(team_lines_by_kind[(side, "Advanced")], side, category)
        rows = [row for row in all_rows if row["player_id"] in ids]
    volume = {"Batting": "plate_appearances", "Pitching": "outs_pitched"}[side]
    if category == "Statcast":
        volume = "pitches"
    return sorted(rows, key=lambda row: -(row.get(volume) or 0))


def has_traded_players(rows: Rows) -> bool:
    """Whether any row's `teams` names more than one team."""
    return any("," in (row.get("teams") or "") for row in rows)


def players(lines_by_kind: dict[tuple[str, str], Rows]) -> list[tuple[str, str]]:
    """(player_id, label) for everyone with a line, sorted by name.

    The label is "Name (teams)". Players are told apart by ID, never by name, so a name two
    players share also shows the ID.
    """
    found: dict[str, tuple[str, str]] = {}
    for rows in lines_by_kind.values():
        for row in rows:
            name = row["player_name"] or row["player_id"]
            found.setdefault(row["player_id"], (name, row["teams"]))
    name_counts: dict[str, int] = {}
    for name, _ in found.values():
        name_counts[name] = name_counts.get(name, 0) + 1
    choices = []
    for player_id, (name, team_names) in found.items():
        label = f"{name} ({team_names})" if team_names else name
        if name_counts[name] > 1:
            label += f" [{player_id}]"
        choices.append((player_id, label))
    return sorted(choices, key=lambda choice: choice[1].casefold())


def lines_for(
    lines_by_kind: dict[tuple[str, str], Rows], player_id: str
) -> dict[tuple[str, str], Rows]:
    """One player's lines, by (side, category), keeping only kinds where they have one."""
    found = {}
    for (side, category), rows in lines_by_kind.items():
        mine = [row for row in rows if row["player_id"] == player_id]
        if mine := side_rows(mine, side, category):
            found[side, category] = mine
    return found


def card_sides(role: str, player_lines_by_kind: dict[tuple[str, str], Rows]) -> list[str]:
    """The sides a player card offers, main side first.

    A two-way player gets both, pitching first. Anyone else gets only their main side; their
    other side (a pitcher's few plate appearances) is folded away by the page.
    """
    has = {side for side, _ in player_lines_by_kind}
    if role == "two_way":
        return [side for side in ("Pitching", "Batting") if side in has]
    main = "Pitching" if role == "pitcher" else "Batting"
    return [main] if main in has else sorted(has)


def fwar_summary(player_lines_by_kind: dict[tuple[str, str], Rows]) -> dict[str, Any] | None:
    """Total, batting and pitching fWAR from a player's FanGraphs line, if the period has one."""
    for side in SIDES:
        rows = player_lines_by_kind.get((side, "Advanced"))
        if rows:
            row = rows[0]
            return {key: row.get(key) for key in ("fwar", "batting_fwar", "pitching_fwar")}
    return None


# ---- Display ------------------------------------------------------------------------------

THREE_PLACES = "rate"  # shown without the leading zero: .331
GAMES_BEHIND = "games_behind"  # the leader shows "-", whole games show no ".0"
PLUS_GAMES = "plus_games"  # negative means ahead: "+4.0"
TWO_PLACES = "%.2f"
ONE_PLACE = "%.1f"
WHOLE = "%d"

# Header and format for each column, in the order tables show them: names, then the stat a
# leaderboard ranks, then volume, then the key stats, then the rest.
COLUMNS: dict[str, tuple[str, str | None]] = {
    "rank": ("Rank", None),
    "status": ("", None),
    "player_name": ("Player", None),
    "team_name": ("Team", None),
    "teams": ("Teams", None),
    "league": ("League", None),
    "division": ("Division", None),
    "plate_appearances": ("PA", None),
    "innings_pitched": ("IP", None),
    "batting_average": ("AVG", THREE_PLACES),
    "on_base_percentage": ("OBP", THREE_PLACES),
    "slugging_percentage": ("SLG", THREE_PLACES),
    "on_base_plus_slugging": ("OPS", THREE_PLACES),
    "home_runs": ("HR", None),
    "runs_batted_in": ("RBI", None),
    "stolen_bases": ("SB", None),
    "earned_run_average": ("ERA", TWO_PLACES),
    "pitcher_strikeouts": ("SO", None),
    "whip": ("WHIP", TWO_PLACES),
    "wins": ("W", None),
    "losses": ("L", None),
    "winning_percentage": ("Pct", THREE_PLACES),
    "games_behind": ("GB", GAMES_BEHIND),
    "wild_card_games_behind": ("WCGB", PLUS_GAMES),
    "last_10": ("L10", None),
    "streak": ("Streak", None),
    "saves": ("SV", None),
    "fwar": ("fWAR", ONE_PLACE),
    "batting_fwar": ("Batting fWAR", ONE_PLACE),
    "pitching_fwar": ("Pitching fWAR", ONE_PLACE),
    "woba": ("wOBA", THREE_PLACES),
    "wrc_plus": ("wRC+", None),
    "fip": ("FIP", TWO_PLACES),
    "xwoba": ("xwOBA", THREE_PLACES),
    "average_exit_velocity": ("Avg exit velo (mph)", ONE_PLACE),
    "hard_hit_rate": ("Hard-hit %", ONE_PLACE),
    "games": ("G", None),
    "games_started": ("GS", None),
    "at_bats": ("AB", None),
    "runs": ("R", None),
    "hits": ("H", None),
    "doubles": ("2B", None),
    "triples": ("3B", None),
    "caught_stealing": ("CS", None),
    "walks": ("BB", None),
    "strikeouts": ("SO", None),
    "hits_allowed": ("H", None),
    "runs_allowed": ("R", None),
    "earned_runs": ("ER", None),
    "home_runs_allowed": ("HR", None),
    "walks_allowed": ("BB", None),
    "pitches": ("Pitches", None),
    "balls_in_play": ("Balls in play", None),
    "measured_balls_in_play": ("Measured", None),
    "hard_hit_balls": ("Hard hit", None),
    "season": ("Season", WHOLE),
}
ORDER = {name: place for place, name in enumerate(COLUMNS)}
# Kept in the rows but never shown: IDs, inputs to a formula, flags the status column says,
# and what the caption says (source, qualifying minimums).
HIDDEN = {
    "player_id",
    "team_id",
    "stat",
    "value",
    "role",
    "outs_pitched",
    "expected_woba_denominator",
    "is_division_leader",
    "wild_card_rank",
    "holds_wild_card",
    "tied",
    "last_10_wins",
    "last_10_losses",
    "qualifying_plate_appearances",
    "qualifying_outs",
    "counts_source",
    "source",
}
SOURCE_NAMES = {
    "lahman": "Lahman",
    "retrosheet": "Retrosheet",
    "fangraphs": "FanGraphs",
    "savant": "Statcast, via Baseball Savant",
}


@dataclass(frozen=True)
class Column:
    name: str
    header: str
    number_format: str | None

    @property
    def is_text(self) -> bool:
        """Formats Streamlit can't draw (.331, "-", "+4.0") are shown as text, right-aligned."""
        return self.number_format in (THREE_PLACES, GAMES_BEHIND, PLUS_GAMES)


def stat_label(stat: str) -> str:
    """A stat's short name for a picker, such as "OPS" for on_base_plus_slugging."""
    return COLUMNS.get(stat, (stat, None))[0]


def columns(
    rows: Rows, stat: str | None = None, hide: tuple[str, ...] = (), only: tuple[str, ...] = ()
) -> list[Column]:
    """The columns to show: key stats first, nothing empty in every row, nothing hidden.

    A leaderboard (`stat` given) puts its stat right after the names. `only` keeps just those
    stat columns plus the names (for one side of a FanGraphs line).
    """
    if not rows:
        return []
    names = [name for name in rows[0] if name not in HIDDEN and name not in hide]
    if only:
        keep = {"rank", "player_name", "teams", "season", *only}
        names = [name for name in names if name in keep]
    names = [name for name in names if any(row.get(name) is not None for row in rows)]

    def place(name: str) -> tuple[int, int]:
        if name == stat:
            return (ORDER["teams"], 1)  # right after the names
        return (ORDER.get(name, len(ORDER)), 0)

    names.sort(key=place)
    return [
        Column(name, *COLUMNS.get(name, (name.replace("_", " ").capitalize(), None)))
        for name in names
    ]


def format_value(value: Any, number_format: str | None) -> Any:
    """A value as the table shows it. Rates and games behind become text; the rest stay numbers."""
    if value is None:
        return None
    if number_format == THREE_PLACES:
        text = f"{value:.3f}"
        return text[1:] if text.startswith("0.") else text.replace("-0.", "-.")
    if number_format == GAMES_BEHIND:
        if value == 0:
            return "-"
        return f"{value:g}" if value == int(value) else f"{value:.1f}"
    if number_format == PLUS_GAMES:
        if value == 0:
            return "-"
        return f"+{-value:.1f}" if value < 0 else f"{value:.1f}"
    return value


def display_rows(rows: Rows, shown: list[Column]) -> Rows:
    """Rows with only the shown columns, values formatted for display."""
    return [{c.name: format_value(row.get(c.name), c.number_format) for c in shown} for row in rows]


def add_standings_columns(rows: Rows) -> Rows:
    """Standings rows with a "7-3" last-10 column and a status: Div, WC1, WC2 and "(tied)"."""
    shown = []
    for row in rows:
        status = ""
        if row.get("is_division_leader"):
            status = "Div"
        elif row.get("holds_wild_card"):
            status = f"WC{row['wild_card_rank']}"
        if status and row.get("tied"):
            status += " (tied)"
        last_10 = f"{row['last_10_wins'] or 0}-{row['last_10_losses'] or 0}"
        shown.append({"status": status, **row, "last_10": last_10})
    return shown


def describe_leaders(side: str, category: str, stat: str, league: str, period: Period) -> str:
    """A heading saying exactly what the leaderboard ranks."""
    who = "batters" if side == "Batting" else "pitchers"
    if category == "Statcast" and side == "Pitching":
        who = "pitchers (allowed)"
    return f"{league} {who}, {stat_label(stat)}, {period.describe()}"


def _names(rows: Rows, column: str) -> list[str]:
    found: set[Any] = {row.get(column) for row in rows}
    return sorted(SOURCE_NAMES.get(str(name), str(name)) for name in found if name)


def _same(rows: Rows, column: str) -> Any:
    values = {row.get(column) for row in rows}
    return values.pop() if len(values) == 1 else None


PA_RATE_STATS = {
    "batting_average",
    "on_base_percentage",
    "slugging_percentage",
    "on_base_plus_slugging",
    "woba",
    "wrc_plus",
}
OUTS_RATE_STATS = {"earned_run_average", "whip", "fip"}


def qualifier(rows: Rows) -> str | None:
    """Which minimum a leaderboard's stat needs: "PA", "outs" or None for counting stats.

    Statcast stats are rates for both sides: batters qualify on PA, pitchers on outs.
    """
    stat = _same(rows, "stat")
    if stat in PA_RATE_STATS:
        return "PA"
    if stat in OUTS_RATE_STATS:
        return "outs"
    if stat in metrics.SAVANT_LEADER_STATS:
        return "outs" if _same(rows, "role") == "pitcher" else "PA"
    return None


def innings(outs: int) -> str:
    """Outs as baseball writes innings: 486 is "162", 163 is "54.1"."""
    whole, rest = divmod(int(outs), 3)
    return f"{whole}.{rest}" if rest else str(whole)


def caption(rows: Rows) -> str:
    """A caption naming the rows' sources and, for a rate-stat leaderboard, who qualified.

    Every answer names its source. Counting stats (HR, fWAR) have no minimum, so only a rate
    stat's own minimum is shown: in PA for batters and in innings for pitchers. It's a number
    when every row shares it; with a date range it can differ by team, so it's the rule.
    """
    text = f"Source: {', '.join(_names(rows, 'source')) or 'none'}"
    unit = qualifier(rows)
    if counts := _names(rows, "counts_source"):
        counted = {"PA": "PA", "outs": "innings"}.get(unit or "", "PA and innings")
        text += f"; {counted} from {', '.join(counts)}"
    if unit == "PA" and any(row.get("qualifying_plate_appearances") for row in rows):
        minimum = _same(rows, "qualifying_plate_appearances")
        text += (
            f". Qualified: {minimum} PA or more" if minimum else ". Qualified: 3.1 PA per team game"
        )
    elif unit == "outs" and any(row.get("qualifying_outs") for row in rows):
        minimum = _same(rows, "qualifying_outs")
        text += (
            f". Qualified: {innings(minimum)} IP or more"
            if minimum
            else ". Qualified: 1 IP per team game"
        )
    return text + "."


def join_caption(*parts: str) -> str:
    """Sentences for one caption, each ending in a period."""
    return " ".join(part if part.endswith(".") else f"{part}." for part in parts if part)
