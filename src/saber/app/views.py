"""The dashboard's logic: which metric each view runs, and how its rows are shown.

The Streamlit page (app/dashboard.py) only draws widgets. Every number it shows comes from a
function in saber.metrics; nothing here queries a table or works out a stat, and nothing knows
what "today" is: the default season is the latest loaded one. This module only picks the
metric, filters and orders its rows, and formats values for display.
"""

from __future__ import annotations

import unicodedata
from collections.abc import MutableMapping
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import duckdb

from saber import glossary, metrics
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
    ("Batting", "Advanced"): (
        "war",
        "batter_war",
        "wrc_plus",
        "woba",
        "isolated_power",
        "babip",
        "walk_rate",
        "strikeout_rate",
        "walks_per_strikeout",
        "wpa",
    ),
    ("Pitching", "Advanced"): (
        "pitcher_war",
        "fip",
        "pitcher_strikeout_rate",
        "pitcher_walk_rate",
        "pitcher_babip",
        "pitcher_wpa",
    ),
    ("Batting", "Statcast"): metrics.SAVANT_LEADER_STATS,
    ("Pitching", "Statcast"): metrics.SAVANT_LEADER_STATS,
}

# The columns that say an Advanced line has a value on that side: WAR, or where it's blank, a rate
# everyone with a PA or batter faced has. Pinch-runners with no PA have only wpa.
ADVANCED_SIDE_STATS = {
    "Batting": ("batter_war", "walk_rate", "wpa"),
    "Pitching": ("pitcher_war", "pitcher_walk_rate"),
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

    @property
    def is_race(self) -> bool:
        """The season's standings, whole or up to a date. A date range isn't a race to a finish,
        so it has no division or wild-card labels."""
        return self.as_of or not self.by_dates


def make_period(kind: str, season: int, first: date, last: date, start: date, end: date) -> Period:
    """The Period a choice in the period bar means. `first` is the season's first game date."""
    if kind == "Whole season":
        return Period(season)
    if kind == "Season as of":
        return Period(season, first, end, as_of=True)
    return Period(season, start, end)


def quick_periods(
    first: date, last: date, all_star_break: tuple[date, date] | None = None
) -> dict[str, tuple[date, date]]:
    """The "Quick dates" choices: label -> (start, end), all inside the loaded games.

    Each month with games, the halves split at the All-Star break (when the schedule shows
    one), and the last 7, 14 and 30 days counted back from the last loaded game, never today.
    """
    choices: dict[str, tuple[date, date]] = {}
    month = date(first.year, first.month, 1)
    while month <= last:
        following = date(month.year + month.month // 12, month.month % 12 + 1, 1)
        choices[f"{month:%B}"] = (max(month, first), min(following - timedelta(days=1), last))
        month = following
    if all_star_break:
        before, after = all_star_break
        choices[f"First half (through {before:%b} {before.day})"] = (first, before)
        choices[f"Second half ({after:%b} {after.day} on)"] = (after, last)
    for days in (7, 14, 30):
        choices[f"Last {days} days"] = (max(last - timedelta(days=days - 1), first), last)
    return choices


def all_star_break(con: duckdb.DuckDBPyConnection, season: int) -> tuple[date, date] | None:
    """The last game date before the All-Star break and the first after it, if the schedule
    shows one."""
    return metrics.all_star_break(con, season)


def date_note(first: date, last: date) -> str:
    """The line under the date boxes: how typing works and which dates are allowed."""
    return (
        "Pick from the calendar, or type the month, day and year in turn; a typed date "
        "applies when you press Escape or click away. "
        f"Games run from {first:%b} {first.day} to {last:%b} {last.day}, {last.year}."
    )


def sentence(text: str) -> str:
    """Text with its first letter capitalized and the rest left alone ("Jun 1", not "jun 1")."""
    return text[:1].upper() + text[1:]


def no_games(period: Period) -> str:
    """What every view says when the period has no games."""
    when = f"from {period.describe()}"
    if period.start_date and period.start_date == period.end_date:
        when = f"on {period.start_date:%b} {period.start_date.day}, {period.season}"
    return f"No games were played {when}. Pick other dates."


def seasons(con: duckdb.DuckDBPyConnection) -> list[int]:
    """Seasons to offer, latest first; the first one is the default."""
    return metrics.loaded_seasons(con)


def seasons_phrase(seasons: list[int]) -> str:
    """The loaded seasons in words: "the 2025 season" or "the 2015 to 2026 seasons".

    Two seasons, or a run with a gap in it, are listed, so it never claims a missing season.
    """
    years = sorted(seasons)
    if len(years) == 1:
        return f"the {years[0]} season"
    if len(years) > 2 and years[-1] - years[0] == len(years) - 1:
        return f"the {years[0]} to {years[-1]} seasons"
    return f"the {', '.join(map(str, years[:-1]))} and {years[-1]} seasons"


def ask_intro(seasons: list[int]) -> str:
    """What the Ask tab says it covers, from the loaded seasons."""
    return (
        f"Ask about {seasons_phrase(seasons)} in plain words. Answers come from the same data "
        "as Explore, and each one shows how it was found. It can't predict games. Its stats "
        "are regular season only: it knows who won the pennants and the World Series, but has "
        "no postseason games."
    )


def season_dates(con: duckdb.DuckDBPyConnection, season: int) -> tuple[date, date]:
    """The first and last game dates of a season: the date pickers' limits."""
    return metrics.season_dates(con, season)


# ---- Standings ----------------------------------------------------------------------------


def standings(con: duckdb.DuckDBPyConnection, period: Period, group_by: str = "division") -> Rows:
    """Standings for the period, with games behind measured from the group's leader."""
    if period.start_date and period.end_date:
        start, end = period.start_date, period.end_date
    else:
        start, end = metrics.season_dates(con, period.season)
    return metrics.standings(con, start, end, group_by=group_by)


def wild_card_groups(rows: Rows) -> list[tuple[str, Rows]]:
    """A league's teams split where the races are decided: the division leaders, the teams
    holding a wild card, and the rest chasing one (each in wild-card order)."""
    ordered = wild_card_order(rows)
    groups = [
        ("Division leaders", [row for row in ordered if row["is_division_leader"]]),
        (
            "Wild cards",
            [r for r in ordered if not r["is_division_leader"] and r.get("holds_wild_card")],
        ),
        (
            "Chasing a wild card",
            [r for r in ordered if not r["is_division_leader"] and not r.get("holds_wild_card")],
        ),
    ]
    return [(title, group) for title, group in groups if group]


WILD_CARDS = 3  # in each league


def wild_cards_taken(rows: Rows) -> str | None:
    """Why a league has no wild-card table: each extra co-leader of a division takes a spot."""
    leaders = [row for row in rows if row["is_division_leader"]]
    if len(leaders) - len({row["division"] for row in leaders}) < WILD_CARDS:
        return None
    return f"Teams tied for a division lead hold all three {leaders[0]['league']} wild-card spots."


EARLY_GAMES = 10  # until every team has played this many, the standings say it's early


def early_season(rows: Rows) -> str | None:
    """A warning while some team has played fewer than EARLY_GAMES games."""
    fewest = min((row["wins"] + row["losses"] for row in rows), default=EARLY_GAMES)
    if fewest >= EARLY_GAMES:
        return None
    games = "game" if fewest == 1 else "games"
    return f"Early season: some teams have played only {fewest} {games}."


def wild_card_order(rows: Rows) -> Rows:
    """A league's teams as MLB.com lists them: division leaders, then the wild-card race."""
    leaders = [row for row in rows if row["is_division_leader"]]
    race = sorted(
        (row for row in rows if not row["is_division_leader"]),
        key=lambda row: (row["wild_card_rank"], row["team_name"] or ""),
    )
    return leaders + race


def teams(standings_rows: Rows) -> list[tuple[str, str]]:
    """(team_id, "Team name (code)") for the team picker, sorted by name; codes are searchable."""
    choices = []
    for row in standings_rows:
        name = row["team_name"] or row["team_id"]
        choices.append(
            (row["team_id"], f"{name} ({row['team_code']})" if row.get("team_code") else name)
        )
    return sorted(choices, key=lambda team: team[1])


def team_name(standings_rows: Rows, team_id: str) -> str:
    """A team's name from the standings, or its ID if it has none."""
    row = next((row for row in standings_rows if row["team_id"] == team_id), {})
    return row.get("team_name") or team_id


THIS_PERIOD = " (period)"


def team_summary(standings_rows: Rows, team_id: str, race: bool = True) -> list[tuple[str, str]]:
    """(label, value) headline numbers for a team: record, place in its division and runs.

    Without a `race` (a date range), the place and GB rank only those dates, and say so.
    """
    team = next((row for row in standings_rows if row["team_id"] == team_id), None)
    if team is None:
        return []
    division = [
        row
        for row in standings_rows
        if (row["league"], row["division"]) == (team["league"], team["division"])
    ]
    place = 1 + sum(row["winning_percentage"] > team["winning_percentage"] for row in division)
    suffix = "" if race else THIS_PERIOD
    summary = [
        ("Record", f"{team['wins']}-{team['losses']}"),
        (f"{team['league']} {team['division']}{suffix}", ordinal(place)),
        (f"GB{suffix}", str(format_value(team["games_behind"], GAMES_BEHIND))),
    ]
    for key, label in (("runs_scored", "RS"), ("runs_allowed", "RA"), ("run_differential", "Diff")):
        if team.get(key) is not None:
            value = team[key]
            summary.append((label, f"{value:+d}" if key == "run_differential" else str(value)))
    return summary


def ordinal(number: int) -> str:
    """1st, 2nd, 3rd, 4th."""
    suffix = {1: "st", 2: "nd", 3: "rd"}.get(number if number < 20 else number % 10, "th")
    return f"{number}{suffix}"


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
        case _, "Advanced", False:
            return metrics.advanced_leaders(con, season, stat, league=league, limit=limit)
        case _, "Advanced", True:
            return metrics.advanced_leaders_by_dates(
                con, start, end, stat, league=league, limit=limit
            )
        case _, "Statcast", False:
            return metrics.savant_leaders(con, season, stat, role=role, league=league, limit=limit)
        case _:
            return metrics.savant_leaders_by_dates(
                con, start, end, stat, role=role, league=league, limit=limit
            )


TOP_CHOICES = (5, 10, 25, 50, 100)  # how many leaders to show; 10 by default


# ---- Player and team lines ----------------------------------------------------------------


def lines(
    con: duckdb.DuckDBPyConnection, period: Period, *, by_team: bool = False
) -> dict[tuple[str, str], Rows]:
    """Every player's lines for the period, by (side, category).

    An Advanced line holds both sides, so both keys share it.
    """
    start, end, season = period.start_date, period.end_date, period.season
    if start and end:
        advanced = metrics.advanced_lines_by_dates(con, start, end, by_team=by_team)
        return {
            ("Batting", "Standard"): metrics.batting_lines_by_dates(
                con, start, end, by_team=by_team
            ),
            ("Pitching", "Standard"): metrics.pitching_lines_by_dates(
                con, start, end, by_team=by_team
            ),
            ("Batting", "Advanced"): advanced,
            ("Pitching", "Advanced"): advanced,
            ("Batting", "Statcast"): metrics.savant_lines_by_dates(
                con, start, end, role="batter", by_team=by_team
            ),
            ("Pitching", "Statcast"): metrics.savant_lines_by_dates(
                con, start, end, role="pitcher", by_team=by_team
            ),
        }
    advanced = metrics.advanced_season_lines(con, season, season, by_team=by_team)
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

    An Advanced line covers both sides, so an Advanced table keeps rows with a value there.
    """
    if category == "Advanced":
        stats = ADVANCED_SIDE_STATS[side]
        return [row for row in rows if any(row.get(stat) is not None for stat in stats)]
    if category == "Statcast":
        return [row for row in rows if row.get("pitches")]
    if side == "Batting":
        return [row for row in rows if row.get("plate_appearances")]
    return [row for row in rows if row.get("outs_pitched") or row.get("games")]


def for_team(
    team_lines_by_kind: dict[tuple[str, str], Rows], team_id: str, side: str, category: str
) -> Rows:
    """Every player who appeared for a team on one side, busiest first.

    An Advanced row can have WAR without a plate appearance, so those rows are kept only for
    players in the team's Standard table.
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
        rows = [row for row in all_rows if row["team_id"] == team_id and row["player_id"] in ids]
    volume = {"Batting": "plate_appearances", "Pitching": "outs_pitched"}[side]
    if category == "Statcast":
        volume = "pitches"
    return sorted(rows, key=lambda row: -(row.get(volume) or 0))


def players(lines_by_kind: dict[tuple[str, str], Rows]) -> list[tuple[str, str]]:
    """(player_id, label) for everyone with a line, sorted by name.

    The label is "Name (teams)", plus the name without accents when it has any. Players are
    told apart by ID, never by name: two players with the same name and teams also show it.
    """
    found: dict[str, tuple[str, str]] = {}
    for rows in lines_by_kind.values():
        for row in rows:
            name = row["player_name"] or row["player_id"]
            found.setdefault(row["player_id"], (name, row.get("team_codes") or row["teams"]))
    label_counts: dict[str, int] = {}
    labels = {}
    for player_id, (name, team_names) in found.items():
        label = f"{name} ({team_names})" if team_names else name
        if (plain := unaccented(name)) != name:
            label += f" · {plain}"  # so typing "Pena" finds Peña
        labels[player_id] = label
        label_counts[label] = label_counts.get(label, 0) + 1
    choices = [
        (player_id, f"{label} [{player_id}]" if label_counts[label] > 1 else label)
        for player_id, label in labels.items()
    ]
    return sorted(choices, key=lambda choice: unaccented(choice[1]).casefold())


def unaccented(text: str) -> str:
    """Text without accents: "Peña" becomes "Pena"."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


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


def card_rows(
    player_lines_by_kind: dict[tuple[str, str], Rows],
    team_lines_by_kind: dict[tuple[str, str], Rows],
    player_id: str,
    side: str,
    category: str,
) -> Rows:
    """A player card's rows for one table: a traded player gets a row per team, then a total."""
    rows = player_lines_by_kind.get((side, category), [])
    if not rows:
        return rows
    all_rows = team_lines_by_kind.get((side, category), [])
    by_team = [row for row in side_rows(all_rows, side, category) if row["player_id"] == player_id]
    if len(by_team) < 2:
        return rows
    volume = VOLUME[side, category]
    return [
        *sorted(by_team, key=lambda row: -(row.get(volume) or 0)),
        *({**row, "teams": "Total", "team_codes": "Total"} for row in rows),
    ]


def with_season(rows: Rows, period: Period) -> Rows:
    """Rows that each name their season, for a player card, over a date range too."""
    return [{**row, "season": period.season} for row in rows]


VOLUME = {
    ("Batting", "Standard"): "plate_appearances",
    ("Pitching", "Standard"): "outs_pitched",
    ("Batting", "Advanced"): "plate_appearances",
    ("Pitching", "Advanced"): "outs_pitched",
    ("Batting", "Statcast"): "pitches",
    ("Pitching", "Statcast"): "pitches",
}
# A card's headline numbers: (category, stat) for each side, shown above its tables.
CARD_TILES = {
    "Batting": (
        ("Advanced", "batter_war"),
        ("Advanced", "wrc_plus"),
        ("Standard", "on_base_plus_slugging"),
        ("Statcast", "xwoba"),
    ),
    "Pitching": (
        ("Advanced", "pitcher_war"),
        ("Standard", "earned_run_average"),
        ("Advanced", "fip"),
        ("Standard", "whip"),
    ),
}


def card_tiles(
    player_lines_by_kind: dict[tuple[str, str], Rows], side: str
) -> list[tuple[str, str, str]]:
    """(label, value, source) for a card's headline numbers that the period has."""
    tiles = []
    for category, stat in CARD_TILES[side]:
        rows = player_lines_by_kind.get((side, category))
        if not rows or rows[-1].get(stat) is None:
            continue
        row = rows[-1]  # the player's whole line (a total when split by team)
        header, number_format = COLUMNS[stat]
        header = SIDE_HEADERS.get(stat, header)
        value = format_value(row[stat], number_format)
        if number_format in (TWO_PLACES, ONE_PLACE):
            value = number_format % value
        named = SOURCE_NAMES.get(row["source"], row["source"])
        if stat in WAR_STATS:
            named += WAR_ALSO_FROM
        tiles.append((header, str(value), named))
    return tiles


def tiles_caption(tiles: list[tuple[str, str, str]]) -> str:
    """Which source each headline number comes from: "Source: OPS from Lahman; ..."."""
    by_source: dict[str, list[str]] = {}
    for label, _, source in tiles:
        by_source.setdefault(source, []).append(label)
    parts = [f"{' and '.join(labels)} from {source}" for source, labels in by_source.items()]
    return f"Source: {'; '.join(parts)}." if parts else ""


def total_war_tile(
    player_lines_by_kind: dict[tuple[str, str], Rows],
) -> tuple[str, str, str] | None:
    """(label, value, source) for a player's batting plus pitching WAR, if the period has it."""
    for side in SIDES:
        rows = player_lines_by_kind.get((side, "Advanced"))
        if rows and rows[-1].get("war") is not None:
            row = rows[-1]
            header, number_format = COLUMNS["war"]
            named = SOURCE_NAMES.get(row["source"], row["source"])
            return header, number_format % row["war"], named + WAR_ALSO_FROM
    return None


# ---- Display ------------------------------------------------------------------------------

THREE_PLACES = "rate"  # shown without the leading zero: .331
GAMES_BEHIND = "games_behind"  # the leader shows "-", whole games show no ".0"
PLUS_GAMES = "plus_games"  # negative means ahead: "+4.0"
TWO_PLACES = "%.2f"
ONE_PLACE = "%.1f"
PERCENT = "%.1f%%"  # values are already percentages: 58.2

# Header and format for each column.
COLUMNS: dict[str, tuple[str, str | None]] = {
    "season": ("Season", "%d"),  # a year, so never "2,025"
    "rank": ("Rank", None),
    "status": ("", None),
    "player_name": ("Player", None),
    "team_name": ("Team", None),
    "teams": ("Team", None),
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
    "games_above_500": ("Games above .500", None),
    "wild_card_games_behind": ("WCGB", PLUS_GAMES),
    "runs_scored": ("RS", None),
    "run_differential": ("Diff", None),
    "last_10": ("L10", None),
    "streak": ("Streak", None),
    "saves": ("SV", None),
    "war": ("Total WAR", ONE_PLACE),
    "batter_war": ("Batting WAR", ONE_PLACE),
    "pitcher_war": ("WAR", ONE_PLACE),
    "woba": ("wOBA", THREE_PLACES),
    "wrc_plus": ("wRC+", None),
    "isolated_power": ("ISO", THREE_PLACES),
    "babip": ("BABIP", THREE_PLACES),
    "walk_rate": ("BB%", PERCENT),
    "strikeout_rate": ("K%", PERCENT),
    "walks_per_strikeout": ("BB/K", TWO_PLACES),
    "wpa": ("WPA", TWO_PLACES),
    "fip": ("FIP", TWO_PLACES),
    "pitcher_babip": ("BABIP", THREE_PLACES),
    "pitcher_walk_rate": ("BB%", PERCENT),
    "pitcher_strikeout_rate": ("K%", PERCENT),
    "pitcher_wpa": ("WPA", TWO_PLACES),
    "xwoba": ("xwOBA", THREE_PLACES),
    "average_exit_velocity": ("EV (mph)", ONE_PLACE),
    "hard_hit_rate": ("Hard-hit %", PERCENT),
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
    "hard_hit_balls": ("Hard hit", None),
}
# A stat picker's longer name, where the header is ambiguous out of its table.
PICKER_LABELS = {"pitcher_strikeouts": "SO (strikeouts)"}
# Batting WAR is just "WAR" beside other batting stats, as pitching WAR is beside pitching stats.
SIDE_HEADERS = {"batter_war": "WAR"}
WAR_STATS = {"war", "batter_war", "pitcher_war"}
WAR_ALSO_FROM = " and Statcast"  # framing, popups, fielding and extra bases
# A team's runs allowed are "RA" in the standings, beside RS.
STANDINGS_HEADERS = {"runs_allowed": "RA"}

NAMES = ("rank", "status", "player_name", "team_name", "teams")
ADVANCED_BATTING = (
    "plate_appearances",
    "batter_war", "wrc_plus", "woba", "isolated_power", "babip", "walk_rate", "strikeout_rate",
    "walks_per_strikeout", "wpa",
)  # fmt: skip
ADVANCED_PITCHING = (
    "innings_pitched",
    "pitcher_war", "fip", "earned_run_average", "pitcher_strikeout_rate", "pitcher_walk_rate",
    "pitcher_babip", "pitcher_wpa",
)  # fmt: skip
STATCAST = (
    "xwoba", "average_exit_velocity", "hard_hit_rate", "hard_hit_balls", "balls_in_play", "pitches"
)  # fmt: skip
# The columns each table shows, in order. Leaderboards lead with the ranked stat and a short
# set of key stats. Batting lines put PA, the rates and HR first, so they fit on a small screen,
# then the box-score counts; pitching lines read like a box score. The sample size (PA or IP)
# comes before the rates, on Standard batting and on Advanced tables alike.
LAYOUTS: dict[tuple[str, str, str], tuple[str, ...]] = {
    ("leaders", "Batting", "Standard"): (
        "plate_appearances", "batting_average", "on_base_percentage", "slugging_percentage",
        "on_base_plus_slugging", "home_runs", "runs_batted_in", "stolen_bases",
    ),
    ("lines", "Batting", "Standard"): (
        "plate_appearances", "batting_average", "on_base_percentage", "slugging_percentage",
        "on_base_plus_slugging", "home_runs", "games", "at_bats", "runs", "hits", "doubles",
        "triples", "runs_batted_in", "stolen_bases", "caught_stealing", "walks", "strikeouts",
    ),
    ("leaders", "Pitching", "Standard"): (
        "innings_pitched", "earned_run_average", "whip", "pitcher_strikeouts", "wins", "losses",
        "saves", "games", "games_started",
    ),
    ("lines", "Pitching", "Standard"): (
        "wins", "losses", "earned_run_average", "games", "games_started", "saves",
        "innings_pitched", "hits_allowed", "runs_allowed", "earned_runs", "home_runs_allowed",
        "walks_allowed", "pitcher_strikeouts", "whip",
    ),
    ("leaders", "Batting", "Advanced"): ADVANCED_BATTING,
    ("lines", "Batting", "Advanced"): ADVANCED_BATTING,
    ("leaders", "Pitching", "Advanced"): ADVANCED_PITCHING,
    ("lines", "Pitching", "Advanced"): ADVANCED_PITCHING,
    ("leaders", "Batting", "Statcast"): (*STATCAST, "plate_appearances"),
    ("lines", "Batting", "Statcast"): STATCAST,
    ("leaders", "Pitching", "Statcast"): (*STATCAST, "innings_pitched"),
    ("lines", "Pitching", "Statcast"): STATCAST,
}  # fmt: skip
STANDINGS_LAYOUT = (
    "league", "division", "wins", "losses", "winning_percentage", "games_behind",
    "wild_card_games_behind", "runs_scored", "runs_allowed", "run_differential", "last_10",
    "streak",
)  # fmt: skip
LOWER_IS_BETTER = {
    "earned_run_average",
    "whip",
    "fip",
    "pitcher_babip",
    "pitcher_walk_rate",
    "strikeout_rate",
}
SOURCE_NAMES = {
    "lahman": "Lahman",
    "retrosheet": "Retrosheet",
    "mlb": "the MLB Stats API (provisional)",
    "mlb and retrosheet": "Retrosheet and the MLB Stats API (provisional)",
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
    """A stat's name for a picker, such as "OPS" for on_base_plus_slugging."""
    return PICKER_LABELS.get(stat) or COLUMNS.get(stat, (stat, None))[0]


def lower_is_better(stat: str, role: str | None = None) -> bool:
    """Stats such as ERA and a batter's K% rank lowest first, as does Statcast a pitcher allowed."""
    return stat in LOWER_IS_BETTER or (stat in metrics.SAVANT_LEADER_STATS and role == "pitcher")


def columns(
    rows: Rows,
    layout: tuple[str, ...],
    stat: str | None = None,
    hide: tuple[str, ...] = (),
    *,
    headers: dict[str, str] | None = None,
    first: tuple[str, ...] = (),
) -> list[Column]:
    """The columns to show: names, then the ranked stat, then the layout's columns in order.

    `first` goes before the names, such as the season on a player card. A column is left out
    when it's hidden or empty in every row. The ranked stat's header
    says which way it's ranked: ▼ highest first, ▲ lowest first. `headers` renames columns
    for one kind of table, such as SIDE_HEADERS.
    """
    if not rows:
        return []
    wanted = [*first, *NAMES, *([stat] if stat else []), *(name for name in layout if name != stat)]
    names = [
        name
        for name in dict.fromkeys(wanted)
        if name not in hide and any(row.get(name) is not None for row in rows)
    ]
    shown = []
    for name in names:
        header, number_format = COLUMNS.get(name, (name.replace("_", " ").capitalize(), None))
        header = (headers or {}).get(name, header)
        if name == stat:
            header += " ▲" if lower_is_better(stat, _same(rows, "role")) else " ▼"
        shown.append(Column(name, header, number_format))
    return shown


def column_help(name: str) -> str | None:
    """A column header's tooltip, from context/glossary.md."""
    entry = glossary.by_key().get(name)
    return entry.tooltip() if entry else None


def stat_help(label: str) -> str | None:
    """A headline number's tooltip, found by the label the card shows (WAR, OPS, Total WAR)."""
    label = label.removesuffix(THIS_PERIOD)
    for name, (header, _) in COLUMNS.items():
        headers = (header, PICKER_LABELS.get(name), STANDINGS_HEADERS.get(name))
        if label in headers or label.endswith(f" {header}"):
            return column_help(name)
    return None


def _describe(entry: glossary.Entry) -> str:
    """One markdown line for an entry: label, name, meaning, benchmark, better way and source."""
    text = f"**{entry.label}** ({entry.name}): {entry.means}"
    if entry.good:
        text += f" *Good:* {entry.good}"
    if entry.better:
        text += f" *Better:* {entry.better}."
    return f"- {text} *Source:* {entry.source}."


def anchor(heading: str) -> str:
    """The link target Streamlit gives a markdown heading: "Batting: Advanced" is
    "batting-advanced"."""
    words = "".join(char if char.isalnum() else " " for char in heading.lower()).split()
    return "-".join(words)


def glossary_sections() -> list[tuple[str, str]]:
    """(group, markdown) for the Glossary tab, leaving out terms only the agent uses."""
    sections: dict[str, list[str]] = {}
    for entry in glossary.entries():
        if not entry.agent_only:
            sections.setdefault(entry.group, []).append(_describe(entry))
    return [(group, "\n".join(lines)) for group, lines in sections.items()]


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
    """Rows with only the shown columns, values formatted for display.

    A player's teams show as codes ("ARI, SEA") where the metric gives them, to save space.
    """
    return [
        {
            c.name: format_value(
                (row.get("team_codes") or row.get("teams"))
                if c.name == "teams"
                else row.get(c.name),
                c.number_format,
            )
            for c in shown
        }
        for row in rows
    ]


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


def tie_notes(rows: Rows) -> list[str]:
    """A sentence for each division whose lead is tied, since only one co-leader wins it."""
    leaders: dict[tuple[str, str], list[str]] = {}
    for row in rows:
        if row.get("is_division_leader") and row.get("tied"):
            division = (row["league"], row["division"])
            leaders.setdefault(division, []).append(row["team_name"] or row["team_id"])
    notes = []
    for (league, division), teams in leaders.items():
        if len(teams) < 2:
            continue
        outcome = "one wins the division and the other takes a wild-card spot"
        if len(teams) > 2:
            outcome = "only one can win the division, and the others take wild-card spots"
        named = f"{', '.join(teams[:-1])} and {teams[-1]}"
        notes.append(f"{named} are tied for the {league} {division} lead: {outcome}.")
    return notes


# ---- The season chart ---------------------------------------------------------------------

CHART_HEIGHT = 240  # pixels, axis included
CHART_NOTE = (
    "Each line is a team's wins minus its losses, day by day. A gap of 2 is 1 game in the "
    "standings. Scales differ between divisions. Source: Retrosheet."
)
LineStyle = tuple[Any, list[int], float]
# One (color, dash, width) per team in a division. Every color has at least 3:1 contrast on the
# light and dark themes. Two lines are dashed and the solid ones differ in width, so the five can
# be told apart without color.
LINE_STYLES: tuple[LineStyle, ...] = (
    ("#0072B2", [1, 0], 2.25),
    ("#D55E00", [7, 4], 2),
    ("#009E73", [1, 0], 1.5),
    ("#B8659A", [2, 3], 2),
    ("#A67C00", [1, 0], 3),
)
LABEL_SIZE = 12  # pixels
LABEL_GAP = 15  # pixels between the middles of two line-end labels
LABEL_OFFSET = 14  # pixels from the end of a line to its label


def standings_by_date(con: duckdb.DuckDBPyConnection, period: Period) -> Rows:
    """Every team's record at the end of each day, from opening day to the end of the period."""
    first, last = metrics.season_dates(con, period.season)
    return metrics.standings_by_date(con, first, period.end_date or last)


def same_division(rows: Rows, team: dict[str, Any]) -> Rows:
    """The rows for the teams in `team`'s division."""
    division = (team["league"], team["division"])
    return [row for row in rows if (row["league"], row["division"]) == division]


def last_day(rows: Rows) -> Rows:
    """The rows for the last date in standings_by_date's rows."""
    through = max((row["standings_date"] for row in rows), default=None)
    return [row for row in rows if row["standings_date"] == through]


def no_season_chart(period: Period, rows: Rows) -> str | None:
    """Why there is no season chart for the period, or None when there is one."""
    if not period.is_race:
        return (
            "The season chart runs from opening day. Choose Whole season or Season as of to see it."
        )
    if early_season(last_day(rows)):
        return f"The chart starts once every team has played {EARLY_GAMES} games."
    return None


def _code(row: dict[str, Any]) -> str:
    return row.get("team_code") or row["team_id"]


def _record(row: dict[str, Any]) -> str:
    return f"{row['wins']}-{row['losses']}"


def _listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _short_date(day: date) -> str:
    return f"{day:%b} {day.day}"


def race_sentence(rows: Rows) -> str:
    """Where a division's race stands on the last date: who leads or is tied, and who is next.

    Teams can be level on games with different records, such as 48-37 and 47-36.
    """
    final = last_day(rows)
    places: dict[float, Rows] = {}
    for row in sorted(final, key=lambda row: row["games_behind"]):
        places.setdefault(row["games_behind"], []).append(row)
    leaders, *others = places.values()
    if len(leaders) == 1:
        text = f"{_code(leaders[0])} leads at {_record(leaders[0])}"
    elif len({_record(row) for row in leaders}) == 1:
        text = f"{_listed([_code(row) for row in leaders])} tied at {_record(leaders[0])}"
    else:
        text = f"{_listed([f'{_code(r)} ({_record(r)})' for r in leaders])} tied for the lead"
    if others:
        behind = format_value(others[0][0]["games_behind"], GAMES_BEHIND)
        text += f", {_listed([_code(row) for row in others[0]])} {behind} back"
    return f"Through {_short_date(final[0]['standings_date'])}: {text}."


def line_labels(rows: Rows) -> list[tuple[str, int, list[str]]]:
    """(text, games above .500, team codes) for the labels at the lines' ends.

    Teams with the same record share one label."""
    records: dict[tuple[int, int], Rows] = {}
    for row in last_day(rows):
        records.setdefault((row["wins"], row["losses"]), []).append(row)
    labels = []
    for teams_level in records.values():
        codes = sorted(_code(row) for row in teams_level)
        tied = " (tied)" if len(teams_level) > 1 else ""
        text = f"{', '.join(codes)} {_record(teams_level[0])}{tied}"
        labels.append((text, teams_level[0]["games_above_500"], codes))
    return labels


def spread(positions: list[float], gap: float) -> list[float]:
    """Positions moved as little as possible so that no two are closer than `gap`."""
    order = sorted(range(len(positions)), key=lambda i: positions[i])
    groups: list[list[int]] = []

    def place(group: list[int]) -> list[float]:
        middle = sum(positions[i] for i in group) / len(group)
        return [middle + (n - (len(group) - 1) / 2) * gap for n in range(len(group))]

    for index in order:
        groups.append([index])
        while len(groups) > 1 and place(groups[-1])[0] - place(groups[-2])[-1] < gap:
            groups[-2:] = [groups[-2] + groups[-1]]
    moved = [0.0] * len(positions)
    for group in groups:
        for index, position in zip(group, place(group), strict=True):
            moved[index] = position
    return moved


X_AXIS = {
    "field": "day",
    "type": "temporal",
    "title": None,
    "axis": {"format": "%b", "tickCount": "month", "grid": False},
}


def _by_theme(on_light: str, on_dark: str) -> dict[str, str]:
    """A color the chart picks in the browser from its background, so it's right as soon as the
    theme changes. A color chosen here would keep the old theme's until the next click."""
    return {"expr": f"luminance(background) > 0.5 ? '{on_light}' : '{on_dark}'"}


TEXT_COLOR = _by_theme("#31333F", "#FAFAFA")
NEUTRAL_COLOR = _by_theme("#808495", "#8B8F98")  # lines that aren't a team's


def _points(rows: Rows) -> Rows:
    return [
        {
            "day": _midnight(row["standings_date"]),
            "team": _code(row),
            "margin": row["games_above_500"],
        }
        for row in rows
    ]


def _line_layers(
    lines: Rows,
    labels: list[tuple[str, int, list[str]]],
    styles: dict[str, LineStyle],
    end: date,
    *,
    margins: list[int],
    height: int,
    key_columns: int = 5,
) -> list[dict[str, Any]]:
    """The layers every season chart has: the .500 line, the lines, and their labels.

    `lines` has a day, team and margin (wins minus losses) per point, `labels` are line_labels',
    `styles` has a style per line, and the scale covers `margins` and zero. `key_columns` is how
    many entries of the key fit in a row on a phone.
    """
    low, high = min(0, *margins), max(0, *margins)
    margin = max((high - low) * 0.06, 1)
    low, high = low - margin, high + margin
    # Teams sharing a label need a key, since the label can't say which line is whose.
    shared = any(len(level) > 1 for _, _, level in labels)
    key_rows = -(-len(styles) // key_columns) if shared else 0
    plot_height = height - 50 - 30 * key_rows  # less the date axis and the key
    places = spread([at for _, at, _ in labels], (high - low) * LABEL_GAP / plot_height)
    ends = [
        {"day": _midnight(end), "team": name, "margin": at, "label_y": place}
        for (_, at, level), place in zip(labels, places, strict=True)
        for name in level
    ]
    label_rows = [
        {"day": _midnight(end), "label": text, "margin": place}
        for (text, _, _), place in zip(labels, places, strict=True)
    ]
    title = COLUMNS["games_above_500"][0]
    y = {
        "field": "margin",
        "type": "quantitative",
        "title": title,
        "scale": {"domain": [low, high], "nice": False, "zero": False},
        "axis": {
            "tickMinStep": 1,
            "tickCount": 6,
            "labelExpr": "datum.value === 0 ? '.500' : format(datum.value, '+d')",
        },
    }
    key = {"orient": "top", "title": None, "symbolType": "stroke", "symbolSize": 250}
    key |= {"columnPadding": 6, "labelOffset": 3, "columns": key_columns}
    color, dash, width = (
        {
            "field": "team",
            "type": "nominal",
            # "ordinal" uses the values as given; by default widths are spread evenly instead.
            "scale": {
                "type": "ordinal",
                "domain": list(styles),
                "range": [style[part] for style in styles.values()],
            },
            "legend": key if shared else None,
        }
        for part in range(3)
    )
    line = {"color": color, "strokeDash": dash, "strokeWidth": width}
    return [
        {
            "data": {"values": [{"zero": 0}]},
            "mark": {"type": "rule", "color": NEUTRAL_COLOR},
            "encoding": {"y": {"field": "zero", "type": "quantitative", "title": title}},
        },
        {
            "data": {"values": lines},
            "mark": {"type": "line", "interpolate": "linear"},
            "encoding": {"x": X_AXIS, "y": y, **line},
        },
        {  # from each line's end to its label, which may have moved to make room
            "data": {"values": ends},
            "mark": {"type": "rule", "x2Offset": LABEL_OFFSET},
            "encoding": {
                "x": X_AXIS,
                "x2": {"field": "day"},
                "y": y,
                "y2": {"field": "label_y"},
                **line,
            },
        },
        {
            "data": {"values": label_rows},
            "mark": {
                "type": "text",
                "align": "left",
                "baseline": "middle",
                "dx": LABEL_OFFSET + 3,
                "fontSize": LABEL_SIZE,
                "color": TEXT_COLOR,
            },
            "encoding": {"x": X_AXIS, "y": y, "text": {"field": "label"}},
        },
    ]


def _nearest(name: str, encodings: list[str]) -> dict[str, Any]:
    """A Vega-Lite selection of the mark nearest the pointer."""
    select = {"type": "point", "encodings": encodings, "nearest": True}
    return {"name": name, "select": select | {"on": "pointerover", "clear": "pointerout"}}


def _shown_when(name: str) -> dict[str, Any]:
    """Draw a mark only while the selection `name` holds it."""
    return {"condition": {"param": name, "value": 1, "empty": False}, "value": 0}


def season_chart(rows: Rows) -> dict[str, Any]:
    """A Vega-Lite chart of one division's rows from standings_by_date: a line per team.

    Vega-Lite describes a chart as plain data, which Streamlit draws. Dates carry a time of
    midnight, because the browser reads a bare date as UTC and could show the day before.
    """
    final = last_day(rows)
    codes = sorted(_code(row) for row in final)
    layers = _line_layers(
        _points(rows),
        line_labels(rows),
        dict(zip(codes, LINE_STYLES, strict=False)),
        final[0]["standings_date"],
        margins=[row["games_above_500"] for row in rows],
        height=CHART_HEIGHT,
    )
    teams_listed = [{"field": f"team_{n}", "title": str(n)} for n in range(1, len(codes) + 1)]
    day_line = {  # an upright line at the date nearest the pointer, listing the teams that day
        "data": {"values": day_lists(rows)},
        "params": [_nearest("nearest_day", ["x"])],
        "mark": {"type": "rule", "color": NEUTRAL_COLOR},
        "encoding": {
            "x": X_AXIS,
            "opacity": _shown_when("nearest_day"),
            # A field titled "title" is drawn as the box's heading.
            "tooltip": [{"field": "date", "title": "title"}, *teams_listed],
        },
    }
    return {"height": CHART_HEIGHT, "layer": [*layers, day_line]}


def _midnight(day: date) -> str:
    return f"{day.isoformat()}T00:00:00"


def day_lists(rows: Rows) -> Rows:
    """One row per date: the date in words, then each team in standings order (team_1...)."""
    days: dict[date, dict[str, Any]] = {}
    for row in rows:
        day = row["standings_date"]
        listed = days.setdefault(day, {"day": _midnight(day), "date": _short_date(day)})
        behind = format_value(row["games_behind"], GAMES_BEHIND)
        above = f"{row['games_above_500']:+d}" if row["games_above_500"] else ".500"
        listed[f"team_{len(listed) - 1}"] = f"{_code(row)} {_record(row)}, {above}, GB {behind}"
    return list(days.values())


# ---- The wild-card chart -------------------------------------------------------------------

RACE_HEIGHT = 360  # pixels, axis included
RACE_NOTE = (
    "Each line is a team's wins minus its losses, day by day. A gap of 2 is 1 game in the "
    "standings. On the date viewed, solid lines hold a wild card, dashed lines are the closest "
    "teams chasing one, and grey lines are the rest. Teams far behind run off the bottom."
)
LAST_SPOT = "Last spot"
CHASERS = 3  # teams chasing a wild card to highlight, plus any tied with the third
CHASE_GAMES = 5  # and no further back than this
# Solid for the teams holding a wild card and dashed for those chasing one, reused in turn when
# a tie makes more. As with LINE_STYLES, dashes and widths tell them apart without color.
HOLDER_STYLES: tuple[LineStyle, ...] = (
    ("#0072B2", [1, 0], 2.25),
    ("#009E73", [1, 0], 1.5),
    ("#A67C00", [1, 0], 3),
    ("#7A6FD0", [1, 0], 2.25),
)
CHASER_STYLES: tuple[LineStyle, ...] = (
    ("#D55E00", [7, 4], 2),
    ("#B8659A", [2, 3], 2),
    ("#5B8C2A", [9, 3, 2, 3], 2),
    ("#D1495B", [4, 2], 1.5),
)


def _holders(day: Rows) -> Rows:
    return sorted(
        (row for row in day if row["holds_wild_card"]),
        key=lambda row: (row["wild_card_rank"], _code(row)),
    )


def _outside(day: Rows) -> Rows:
    """The teams with neither a division lead nor a wild card, closest first."""
    return sorted(
        (row for row in day if not row["holds_wild_card"] and not row["is_division_leader"]),
        key=lambda row: (row["wild_card_rank"], _code(row)),
    )


def _last_in(day: Rows) -> Rows:
    """The team, or tied teams, holding a league's last wild-card spot on one date."""
    held = _holders(day)
    return [row for row in held if row["wild_card_rank"] == held[-1]["wild_card_rank"]]


def race_teams(rows: Rows) -> tuple[Rows, Rows]:
    """(teams holding a wild card, closest teams chasing one) on the last date, for a league."""
    final = last_day(rows)
    chasing = [
        row for row in _outside(final) if (row["wild_card_games_behind"] or 0) <= CHASE_GAMES
    ]
    if not _holders(final):  # tied division leaders hold every spot, so there is no line to chase
        return [], []
    if len(chasing) > CHASERS:
        third = chasing[CHASERS - 1]["wild_card_games_behind"]
        chasing = [row for row in chasing if row["wild_card_games_behind"] <= third]
    return _holders(final), chasing


def wild_card_sentence(rows: Rows) -> str:
    """Who holds a league's last wild-card spot on the last date, and by how much."""
    final = last_day(rows)
    league = final[0]["league"]
    through = f"Through {_short_date(final[0]['standings_date'])}"
    last_in = _last_in(final)
    if not last_in:
        return f"{through}: teams tied for division leads hold every {league} wild-card spot."
    names = _listed([_code(row) for row in last_in])
    if len(last_in) == 1:
        text = f"{names} holds the last {league} spot"
    elif last_in[0]["wild_card_tie"]:
        text = f"{names} tied for the last {league} spot"
    else:
        text = f"{names} hold the last {len(last_in)} {league} spots"
    if outside := _outside(final):
        ahead = -last_in[0]["wild_card_games_behind"]
        nearest = max(row["games_above_500"] for row in outside)
        chasing = _listed([_code(r) for r in outside if r["games_above_500"] == nearest])
        if ahead > 0:
            text += f", {ahead:g} {'game' if ahead == 1 else 'games'} ahead of {chasing}"
        else:  # level on games: the teams have played different numbers of them
            text += f", ahead of {chasing} on winning percentage"
    return f"{through}: {text}."


def leaders_not_shown(rows: Rows) -> str:
    """The division leaders on the last date, whom the wild-card chart leaves out."""
    codes = sorted(_code(row) for row in last_day(rows) if row["is_division_leader"])
    return f"Division leaders not shown: {_listed(codes)}."


def _race_points(rows: Rows, shown: set[str]) -> Rows:
    """One point per shown team and date, with the text the hover box lists for it."""
    days: dict[date, Rows] = {}
    for row in rows:
        days.setdefault(row["standings_date"], []).append(row)
    points = []
    for day, teams_that_day in days.items():
        last_in = _last_in(teams_that_day)
        last_spot = "Taken by tied division leaders"
        if last_in:
            last_spot = f"{', '.join(_code(r) for r in last_in)} {_record(last_in[0])}"
        for row in teams_that_day:
            if _code(row) not in shown:
                continue
            behind = format_value(row["wild_card_games_behind"], PLUS_GAMES)
            if row["is_division_leader"]:
                behind = "Leading its division"
            above = f"{row['games_above_500']:+d}" if row["games_above_500"] else ".500"
            points.append(
                {
                    "day": _midnight(day),
                    "margin": row["games_above_500"],
                    "heading": f"{_code(row)}, {_short_date(day)}",
                    "record": _record(row),
                    "above": above,
                    "behind": behind or "-",
                    "last_spot": last_spot,
                }
            )
    return points


def _last_spot_line(rows: Rows) -> Rows:
    """The last wild-card spot's points. Each unbroken run of dates has a number, so the line
    has a gap where tied division leaders hold every spot."""
    spots = {row["standings_date"]: row["last_spot_above_500"] for row in rows}
    points, run = [], 0
    for day in sorted(spots):
        if spots[day] is None:
            run += 1
        else:
            point = {"day": _midnight(day), "team": LAST_SPOT, "margin": spots[day], "run": run}
            points.append(point)
    return points


def wild_card_chart(rows: Rows) -> dict[str, Any]:
    """A Vega-Lite chart of one league's wild-card race, from its standings_by_date rows.

    The teams that matter on the last date have styled, labeled lines; the rest are grey. The
    division leaders on that date are left out. The scale fits the race: a team far out of it
    would flatten the lines that matter, so its line runs off the bottom.
    """
    final = last_day(rows)
    leaders = {_code(row) for row in final if row["is_division_leader"]}
    racing = [row for row in rows if _code(row) not in leaders]
    holders, chasers = race_teams(rows)
    styles = {
        _code(row): among[n % len(among)]
        for group, among in ((holders, HOLDER_STYLES), (chasers, CHASER_STYLES))
        for n, row in enumerate(group)
    }
    labels = line_labels([*holders, *chasers])
    if holders:
        labels.insert(0, (LAST_SPOT, final[0]["last_spot_above_500"], [LAST_SPOT]))
    lines = [point for point in _points(racing) if point["team"] in styles]
    last_spot = _last_spot_line(rows)
    in_race = [point["margin"] for point in (*last_spot, *lines)] or [
        row["games_above_500"] for row in racing
    ]
    layers = _line_layers(
        [*last_spot, *lines],
        labels,
        {LAST_SPOT: (TEXT_COLOR, [10, 4], 3.5), **styles},
        final[0]["standings_date"],
        margins=in_race + [max(row["games_above_500"] for row in racing)],
        height=RACE_HEIGHT,
        key_columns=4,  # "Last spot" is wider than a team's code
    )
    encoding = layers[1]["encoding"]
    encoding["detail"] = {"field": "run"}
    place = {"x": X_AXIS, "y": encoding["y"]}
    bottom = encoding["y"]["scale"]["domain"][0]
    points = _race_points(rows, {_code(row) for row in racing})
    others = {
        "data": {"values": [p for p in _points(racing) if p["team"] not in styles]},
        "mark": {"type": "line", "color": NEUTRAL_COLOR, "strokeWidth": 1, "opacity": 0.45}
        | {"clip": True},
        "encoding": {**place, "detail": {"field": "team"}},
    }
    fields = {"heading": "title", "record": "Record", "above": COLUMNS["games_above_500"][0]}
    fields |= {"behind": COLUMNS["wild_card_games_behind"][0], "last_spot": LAST_SPOT}
    pointer = {  # a dot on the line nearest the pointer
        "data": {"values": [point for point in points if point["margin"] >= bottom]},
        "params": [_nearest("nearest_point", ["x", "y"])],
        "mark": {"type": "point", "filled": True, "size": 60, "color": TEXT_COLOR},
        "encoding": {
            **place,
            "opacity": _shown_when("nearest_point"),
            "tooltip": [{"field": name, "title": title} for name, title in fields.items()],
        },
    }
    return {"height": RACE_HEIGHT, "layer": [layers[0], others, *layers[1:], pointer]}


# ---- Drill paths --------------------------------------------------------------------------
# `state` below is Streamlit's session state. Opening a card or a team bumps "table_round",
# which every clickable table puts in its key, so the tick that opened it is cleared.


def table_key(state: MutableMapping[str, Any], name: str, *parts: Any) -> str:
    """A clickable table's key: its name, what it shows (stat, period...) and the round.

    A new stat or period gives a new key, so a tick never moves onto another player.
    """
    return "|".join([name, *(str(part) for part in parts), str(state.get("table_round", 0))])


def _next_round(state: MutableMapping[str, Any]) -> None:
    state["table_round"] = state.get("table_round", 0) + 1


# The top tabs are Ask, Explore and Glossary; Explore shows one of these views at a time.
EXPLORE_VIEWS = ("Standings", "Leaders", "Teams", "Players")

# Shown at the bottom of every page. Retrosheet requires its sentence word for word, and SABR
# and Chadwick require credit.
RETROSHEET_NOTICE = (
    "The information used here was obtained free of charge from and is copyrighted by Retrosheet. "
    'Interested parties may contact Retrosheet at "www.retrosheet.org".'
)
CREDITS = (
    f"{RETROSHEET_NOTICE} Season stats: Lahman Baseball Database, SABR (CC BY-SA 3.0). "
    "Player IDs: Chadwick Baseball Bureau. Tracking data: Statcast, via Baseball Savant. "
    "Constants and park factors: FanGraphs."
)


def open_view(state: MutableMapping[str, Any], view: str) -> None:
    """Switch to the Explore tab and one of its views."""
    state["main_tab"] = "Explore"
    state["explore_view"] = view


def show_player(
    state: MutableMapping[str, Any], player_id: str, came_from: tuple[str, str] | None = None
) -> None:
    """Open a player's card on the Players view.

    `came_from` is (view, label), such as ("Leaders", "Leaders"): the card's Back button.
    """
    state["player"] = player_id
    open_view(state, "Players")
    state["came_from"] = came_from
    _next_round(state)


def show_team(state: MutableMapping[str, Any], team_id: str) -> None:
    """Open a team on the Teams tab."""
    state["team"] = team_id
    open_view(state, "Teams")
    _next_round(state)


def go_back(state: MutableMapping[str, Any]) -> None:
    """Return from a player card to the view it was opened from."""
    if came_from := state.pop("came_from", None):
        open_view(state, came_from[0])


def picked_row(state: MutableMapping[str, Any], table_key: str) -> int | None:
    """The row ticked in a table, if any (a click can also untick it)."""
    rows = state[table_key]["selection"]["rows"]
    return rows[0] if rows else None


def player_teams(team_lines_by_kind: dict[tuple[str, str], Rows], player_id: str) -> Rows:
    """(team_id, team name) for each team a player appeared for in the period, busiest first."""
    volume: dict[tuple[str, str], int] = {}
    for side in SIDES:
        rows = side_rows(team_lines_by_kind.get((side, "Standard"), []), side, "Standard")
        for row in rows:
            if row["player_id"] == player_id and row.get("team_id"):
                team = (row["team_id"], row.get("teams") or row["team_id"])
                busy = row.get(VOLUME[side, "Standard"]) or 0
                volume[team] = volume.get(team, 0) + busy
    return [
        {"team_id": team_id, "team_name": name}
        for (team_id, name), _ in sorted(volume.items(), key=lambda item: -item[1])
    ]


def describe_leaders(side: str, category: str, stat: str, league: str, period: Period) -> str:
    """A heading saying exactly what the leaderboard ranks."""
    who = "batters" if side == "Batting" else "pitchers"
    if category == "Statcast" and side == "Pitching":
        who = "pitchers (allowed)"
    if stat == "war":  # batting plus pitching
        who = "players"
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
    "isolated_power",
    "babip",
    "walk_rate",
    "strikeout_rate",
    "walks_per_strikeout",
}
OUTS_RATE_STATS = {
    "earned_run_average",
    "whip",
    "fip",
    "pitcher_babip",
    "pitcher_walk_rate",
    "pitcher_strikeout_rate",
}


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


# Columns of an Advanced or Statcast row that come from the season totals (counts_source).
COUNTED = (
    ("earned_run_average", "ERA"),
    ("plate_appearances", "PA"),
    ("innings_pitched", "innings"),
)


def innings(outs: int) -> str:
    """Outs as baseball writes innings: 486 is "162", 163 is "54.1"."""
    whole, rest = divmod(int(outs), 3)
    return f"{whole}.{rest}" if rest else str(whole)


def caption(rows: Rows, shown: tuple[str, ...] = ()) -> str:
    """A caption naming the rows' sources, and which counts came from the season totals.

    Every answer names its source. Who qualified is said above the table (qualifier_line).
    """
    text = f"Source: {', '.join(_names(rows, 'source')) or 'none'}"
    if WAR_STATS & {*shown} and _names(rows, "source"):
        text += "; WAR also uses Statcast"
    unit = qualifier(rows)
    if counts := _names(rows, "counts_source"):
        named = [
            label
            for column, label in COUNTED
            if column in shown or (not shown and label == {"PA": "PA", "outs": "innings"}.get(unit))
        ]
        if named or not shown:  # a table showing none of these counts credits nothing for them
            text += f"; {' and '.join(named or ['PA and innings'])} from {', '.join(counts)}"
    return text + "."


def qualifier_line(rows: Rows, team_minimums: Rows = ()) -> str | None:
    """Who a rate-stat leaderboard lists, as a number: "Qualified: 502 PA or more."

    Counting stats (HR, WAR, WPA) have no minimum. Over a date range the minimum depends on the
    team's games, so it is the rule plus the range across teams, from `team_minimums`
    (metrics.team_qualifiers for the same dates).
    """
    unit = qualifier(rows)
    if unit == "PA":
        column, rule, suffix, show = "qualifying_plate_appearances", "3.1 PA", "PA", str
    elif unit == "outs":
        column, rule, suffix, show = "qualifying_outs", "1 IP", "IP", innings
    else:
        return None
    if not any(row.get(column) for row in rows):
        return None
    if minimum := _same(rows, column):
        return f"Qualified: {show(minimum)} {suffix} or more."
    values = sorted({row[column] for row in team_minimums if row.get(column)})
    if not values:
        return f"Qualified: {rule} per team game."
    spread = show(values[0]) if len(values) == 1 else f"{show(values[0])} to {show(values[-1])}"
    return f"Qualified: {rule} per team game, which is {spread} {suffix} for these dates."


def team_qualifiers(con: duckdb.DuckDBPyConnection, period: Period) -> Rows:
    """Each team's minimum PA and outs to qualify over the period (whole season included)."""
    if period.start_date and period.end_date:
        start, end = period.start_date, period.end_date
    else:
        start, end = metrics.season_dates(con, period.season)
    return metrics.team_qualifiers(con, start, end)


QUALIFYING = {
    "Batting": ("qualifying_plate_appearances", "plate_appearances"),
    "Pitching": ("qualifying_outs", "outs_pitched"),
}


def team_minimum(team_minimums: Rows, team_id: str, side: str) -> int | None:
    """A team's minimum for one side over the period: PA for batters, outs for pitchers."""
    column = QUALIFYING[side][0]
    return next((row[column] for row in team_minimums if row["team_id"] == team_id), None)


def qualified_label(minimum: int, side: str) -> str:
    """The Teams toggle's label: "Qualified only: 84+ PA", or IP for pitchers."""
    if side == "Pitching":
        return f"Qualified only: {innings(minimum)}+ IP"
    return f"Qualified only: {minimum}+ PA"


def qualified_only(
    rows: Rows,
    team_lines_by_kind: dict[tuple[str, str], Rows],
    team_id: str,
    side: str,
    minimum: int,
) -> Rows:
    """A team table's rows for players who reached the minimum for that team in the period.

    Judged on the player's Standard line for the team, whatever the table's category.
    """
    volume = QUALIFYING[side][1]
    ids = {
        row["player_id"]
        for row in for_team(team_lines_by_kind, team_id, side, "Standard")
        if (row.get(volume) or 0) >= minimum
    }
    return [row for row in rows if row["player_id"] in ids]


def join_caption(*parts: str) -> str:
    """Sentences for one caption, each ending in a period."""
    return " ".join(part if part.endswith(".") else f"{part}." for part in parts if part)
