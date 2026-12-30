"""Tests for the dashboard: which metric each view calls, how rows are shown, and the page."""

import json
import os
import sys
import types
from datetime import date, timedelta
from functools import partial
from pathlib import Path

import pytest
import streamlit as st
from streamlit.runtime.scriptrunner_utils.exceptions import StopException
from streamlit.testing.v1 import AppTest
from test_metrics import (
    add_game,
    add_team,
    build_season_tables,
    game_batting,
    insert,
    lahman_batting,
)

from saber import glossary, metrics
from saber.app import reload, views
from saber.app.views import Period
from saber.db import connect, create_raw_tables
from saber.transform import run_transforms

APP = Path(views.__file__).with_name("dashboard.py")
FIRST, LAST = date(2025, 3, 18), date(2025, 9, 28)
START, END = date(2025, 5, 1), date(2025, 5, 31)
MAY = Period(2025, START, END)


# ---- Periods ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"start_date": START}, "both dates"),
        ({"start_date": END, "end_date": START}, "after the end"),
        ({"start_date": date(2024, 9, 1), "end_date": END}, "2025 season"),
    ],
)
def test_a_period_refuses_bad_dates(kwargs, message):
    with pytest.raises(ValueError, match=message):
        Period(2025, **kwargs)


def test_each_period_choice_makes_its_period_and_describes_itself():
    whole = views.make_period("Whole season", 2025, FIRST, LAST, START, END)
    as_of = views.make_period("Season as of", 2025, FIRST, LAST, START, date(2025, 9, 1))
    dates = views.make_period("Date range", 2025, FIRST, LAST, START, END)
    assert whole == Period(2025)
    assert (as_of.start_date, as_of.end_date) == (FIRST, date(2025, 9, 1))
    assert (dates.start_date, dates.end_date) == (START, END)
    assert [p.describe() for p in (whole, as_of, dates)] == [
        "2025 season",
        "2025 season through Sep 1",
        "May 1 to May 31, 2025",
    ]
    assert [p.is_race for p in (whole, as_of, dates)] == [True, True, False]


def test_a_period_without_games_names_its_dates():
    first, last = date(2025, 7, 14), date(2025, 7, 16)
    assert views.no_games(Period(2025, first, last)) == (
        "No games were played from Jul 14 to Jul 16, 2025. Pick other dates."
    )
    assert views.no_games(Period(2025, first, first)) == (
        "No games were played on Jul 14, 2025. Pick other dates."
    )


# ---- Which metric each view calls ---------------------------------------------------------


@pytest.fixture
def calls(monkeypatch):
    """Replace the metrics functions with fakes that record their name and arguments."""
    seen = []
    names = [name for name in dir(metrics) if name.endswith(("_leaders", "_lines", "_by_dates"))]
    for name in [*names, "standings", "season_dates", "loaded_seasons", "player_roles"]:

        def fake(con, *args, _name=name, **kwargs):
            seen.append((_name, args, kwargs))
            if _name == "season_dates":
                return (FIRST, LAST)
            return []

        monkeypatch.setattr(metrics, name, fake)
    return seen


@pytest.mark.parametrize(
    ("side", "category", "period", "name", "args", "role"),
    [
        ("Batting", "Standard", Period(2025), "batting_leaders", (2025,), None),
        ("Batting", "Standard", MAY, "batting_leaders_by_dates", (START, END), None),
        ("Pitching", "Standard", Period(2025), "pitching_leaders", (2025,), None),
        ("Pitching", "Standard", MAY, "pitching_leaders_by_dates", (START, END), None),
        ("Batting", "Advanced", Period(2025), "advanced_leaders", (2025,), None),
        ("Pitching", "Advanced", MAY, "advanced_leaders_by_dates", (START, END), None),
        ("Batting", "Statcast", Period(2025), "savant_leaders", (2025,), "batter"),
        ("Pitching", "Statcast", MAY, "savant_leaders_by_dates", (START, END), "pitcher"),
    ],
)  # fmt: skip
def test_each_leaderboard_calls_its_metric_with_the_choices(
    calls, side, category, period, name, args, role
):
    views.leaders(None, side, category, period, "xwoba", league="AL", limit=5)
    called, called_args, kwargs = calls[0]
    assert (called, called_args) == (name, (*args, "xwoba"))
    assert (kwargs["league"], kwargs["limit"], kwargs.get("role")) == ("AL", 5, role)


def test_unknown_leaderboards_are_refused():
    with pytest.raises(ValueError, match="unknown leaderboard"):
        views.leaders(None, "Fielding", "Standard", Period(2025), "errors")


def test_stats_are_grouped_by_side_and_type_with_hr_and_era_first():
    assert views.LEADER_STATS["Batting", "Standard"][0] == "home_runs"
    assert views.LEADER_STATS["Pitching", "Standard"][0] == "earned_run_average"
    # Total WAR leads Batting, since "who leads in WAR" means total.
    assert views.LEADER_STATS["Batting", "Advanced"][:2] == ("war", "batter_war")
    assert views.LEADER_STATS["Pitching", "Advanced"][:2] == ("pitcher_war", "fip")
    every_stat = set(metrics.BATTING_LEADER_STATS) | set(metrics.PITCHING_LEADER_STATS)
    every_stat |= set(metrics.ADVANCED_LEADER_STATS)
    assert every_stat <= {s for stats in views.LEADER_STATS.values() for s in stats}


def test_standings_use_the_seasons_dates_and_the_group(calls):
    views.standings(None, Period(2025), "league")
    views.standings(None, Period(2025, START, END))
    standings_calls = [(args, kwargs) for name, args, kwargs in calls if name == "standings"]
    assert standings_calls == [
        ((FIRST, LAST), {"group_by": "league"}),
        ((START, END), {"group_by": "division"}),
    ]


def test_lines_cover_every_table_for_seasons_and_dates_and_split_by_team(calls):
    every_table = {(side, cat) for side in views.SIDES for cat in views.CATEGORIES}
    assert set(views.lines(None, Period(2025))) == every_table
    assert set(views.team_lines(None, Period(2025, START, END))) == every_table
    assert "advanced_lines_by_dates" in {name for name, _, _ in calls}
    assert all(kwargs.get("by_team") for name, _, kwargs in calls if name.endswith("by_dates"))


# ---- Players and teams --------------------------------------------------------------------

SMITH_1 = {"player_id": "smitj001", "player_name": "John Smith", "teams": "Alphas"}
SMITH_2 = {"player_id": "smitj002", "player_name": "John Smith", "teams": "Betas"}
ADAMS = {"player_id": "adama001", "player_name": "Ann Adams", "teams": "Alphas, Betas"}
LINES = {
    ("Batting", "Standard"): [
        SMITH_1 | {"team_id": "AAA", "plate_appearances": 600},
        SMITH_2 | {"team_id": "BBB", "plate_appearances": 2},
        ADAMS | {"team_id": "AAA", "plate_appearances": 100},
        ADAMS | {"team_id": "BBB", "plate_appearances": 300},
    ],
    ("Pitching", "Standard"): [
        SMITH_2 | {"team_id": "BBB", "games": 30, "outs_pitched": 500},
        SMITH_1 | {"team_id": "AAA", "games": 0, "outs_pitched": 0},  # a batting-only row
    ],
    ("Batting", "Advanced"): [
        SMITH_1
        | {
            "team_id": "AAA",
            "batter_war": 3.0,
            "war": 3.0,
            "source": "retrosheet",
            "walk_rate": 9.0,
        },
        ADAMS | {"team_id": "AAA", "walk_rate": 10.0},
        ADAMS | {"team_id": "BBB", "walk_rate": 8.0},
    ],
    ("Pitching", "Advanced"): [
        SMITH_2 | {"team_id": "BBB", "batter_war": None, "pitcher_war": 2.1, "war": 2.1}
    ],
    ("Batting", "Statcast"): [SMITH_1 | {"team_id": "AAA", "pitches": 2000}],
    ("Pitching", "Statcast"): [],
}


def test_players_are_told_apart_by_id_not_name():
    same_teams = {("Batting", "Standard"): [SMITH_1, SMITH_2 | {"teams": "Alphas"}]}
    assert views.players(same_teams) == [
        ("smitj001", "John Smith (Alphas) [smitj001]"),
        ("smitj002", "John Smith (Alphas) [smitj002]"),
    ]


def test_player_labels_show_ids_only_when_name_and_teams_match():
    # Regression: shared names showed an ID like "[garcl007]" even when their teams differed.
    assert views.players(LINES) == [
        ("adama001", "Ann Adams (Alphas, Betas)"),
        ("smitj001", "John Smith (Alphas)"),
        ("smitj002", "John Smith (Betas)"),
    ]


def test_accented_names_can_be_found_without_accents():
    # Regression: typing "pena" didn't find Peña.
    lines = {("Batting", "Standard"): [{"player_id": "penaj001", "player_name": "Jeremy Peña",
                                        "teams": "Astros"}]}  # fmt: skip
    assert views.players(lines) == [("penaj001", "Jeremy Peña (Astros) · Jeremy Pena")]
    assert views.unaccented("Ramírez Suárez") == "Ramirez Suarez"


def test_a_players_lines_keep_only_the_sides_he_played():
    assert list(views.lines_for(LINES, "smitj002")) == [
        ("Batting", "Standard"),
        ("Pitching", "Standard"),
        ("Pitching", "Advanced"),
    ]
    smith = views.lines_for(LINES, "smitj001")
    assert ("Pitching", "Standard") not in smith  # no outs and no games
    assert views.total_war_tile(smith) == ("Total WAR", "3.0", "Retrosheet and Statcast")
    assert views.total_war_tile({}) is None


def test_cards_show_the_main_side_first_and_both_only_for_two_way_players():
    both = {("Batting", "Standard"): [{}], ("Pitching", "Standard"): [{}]}
    assert views.card_sides("two_way", both) == ["Pitching", "Batting"]
    assert views.card_sides("pitcher", both) == ["Pitching"]
    assert views.card_sides("batter", both) == ["Batting"]
    assert views.card_sides("pitcher", {("Batting", "Standard"): [{}]}) == ["Batting"]


def test_a_team_lists_everyone_who_appeared_for_it_busiest_first():
    batting = views.for_team(LINES, "BBB", "Batting", "Standard")
    assert [(r["player_id"], r["plate_appearances"]) for r in batting] == [
        ("adama001", 300),
        ("smitj002", 2),
    ]
    assert [r["player_id"] for r in views.for_team(LINES, "AAA", "Pitching", "Standard")] == []
    advanced = views.for_team(LINES, "BBB", "Batting", "Advanced")
    # Only her line for this team, and smitj002 has no batting line.
    assert [(r["player_id"], r["walk_rate"]) for r in advanced] == [("adama001", 8.0)]
    assert [r["player_id"] for r in views.for_team(LINES, "AAA", "Batting", "Statcast")] == [
        "smitj001"
    ]


def test_a_traded_players_advanced_card_has_a_row_per_team_and_a_total():
    total = ADAMS | {"team_id": None, "batter_war": 1.5, "walk_rate": 9.0}
    mine = {("Batting", "Advanced"): [total]}
    rows = views.card_rows(mine, LINES, "adama001", "Batting", "Advanced")
    assert [(r["teams"], r["walk_rate"], r.get("batter_war")) for r in rows][-1] == (
        "Total", 9.0, 1.5
    )  # fmt: skip
    assert len(rows) == 3


# ---- Display ------------------------------------------------------------------------------


def test_batting_lines_put_the_rates_first():
    # Regression: on a team's page at 1024 px, AVG to OPS were the last columns, off screen.
    layout = views.LAYOUTS["lines", "Batting", "Standard"]
    assert [views.COLUMNS[name][0] for name in layout] == [
        "PA", "AVG", "OBP", "SLG", "OPS", "HR", "G", "AB", "R", "H", "2B", "3B", "RBI", "SB",
        "CS", "BB", "SO",
    ]  # fmt: skip


def test_lines_follow_their_layout_and_leave_out_empty_columns():
    row = {
        "player_id": "x", "player_name": "Ann", "teams": "Alphas", "games": 150, "runs": 90,
        "home_runs": 30, "batting_average": 0.3, "doubles": None, "source": "lahman",
        "qualifying_plate_appearances": 502,
    }  # fmt: skip
    layout = views.LAYOUTS["lines", "Batting", "Standard"]
    shown = [c.name for c in views.columns([row], layout)]
    assert shown == ["player_name", "teams", "batting_average", "home_runs", "games", "runs"]
    assert [c.name for c in views.columns([row], layout, hide=("teams",))][:2] == [
        "player_name",
        "batting_average",
    ]
    assert views.columns([], layout) == []


def test_advanced_tables_put_the_sample_size_before_the_rates():
    # The same place as on Standard tables: a rate over a few PA or innings says little.
    for table in ("leaders", "lines"):
        assert views.LAYOUTS[table, "Batting", "Advanced"][0] == "plate_appearances"
        assert views.LAYOUTS[table, "Pitching", "Advanced"][0] == "innings_pitched"


def test_statcast_counts_sit_beside_their_rates_and_pa_only_on_leaderboards():
    leaders = views.LAYOUTS["leaders", "Batting", "Statcast"]
    lines = views.LAYOUTS["lines", "Batting", "Statcast"]
    assert leaders.index("hard_hit_balls") == leaders.index("hard_hit_rate") + 1
    assert leaders[-1] == "plate_appearances" and "plate_appearances" not in lines
    assert views.LAYOUTS["leaders", "Pitching", "Statcast"][-1] == "innings_pitched"


def test_every_column_a_metric_returns_for_a_table_has_a_header():
    for layout in [*views.LAYOUTS.values(), views.STANDINGS_LAYOUT]:
        assert all(name in views.COLUMNS for name in layout)


def test_pitching_lines_lead_with_the_record_and_standings_with_wins():
    pitching = {"wins": 10, "losses": 3, "innings_pitched": "187.2", "earned_run_average": 1.97}
    layout = views.LAYOUTS["lines", "Pitching", "Standard"]
    assert [c.name for c in views.columns([pitching], layout)] == [
        "wins", "losses", "earned_run_average", "innings_pitched"
    ]  # fmt: skip
    standings = {"team_name": "A", "streak": "W2", "wins": 9, "losses": 3, "games_behind": 0.0}
    assert [c.name for c in views.columns([standings], views.STANDINGS_LAYOUT)] == [
        "team_name", "wins", "losses", "games_behind", "streak"
    ]  # fmt: skip


def test_a_leaderboard_puts_its_stat_right_after_the_names_and_marks_its_direction():
    row = {"rank": 1, "player_name": "Cal", "teams": "M", "stat": "runs_batted_in", "value": 9}
    row |= {"plate_appearances": 700, "home_runs": 60, "runs_batted_in": 9}
    layout = views.LAYOUTS["leaders", "Batting", "Standard"]
    shown = views.columns([row], layout, "runs_batted_in")
    assert [(c.name, c.header) for c in shown] == [
        ("rank", "Rank"),
        ("player_name", "Player"),
        ("teams", "Team"),
        ("runs_batted_in", "RBI ▼"),
        ("plate_appearances", "PA"),
        ("home_runs", "HR"),
    ]
    era = {"rank": 1, "player_name": "Pat", "earned_run_average": 2.0}
    pitching = views.LAYOUTS["leaders", "Pitching", "Standard"]
    assert views.columns([era], pitching, "earned_run_average")[2].header == "ERA ▲"
    allowed = {"rank": 1, "player_name": "Pat", "role": "pitcher", "xwoba": 0.25}
    statcast = views.LAYOUTS["leaders", "Pitching", "Statcast"]
    assert views.columns([allowed], statcast, "xwoba")[2].header == "xwOBA ▲"


def test_a_sides_own_war_is_headed_war_in_its_table():
    row = {"player_name": "Ann", "batter_war": 3.0, "wrc_plus": 140}
    layout = views.LAYOUTS["lines", "Batting", "Advanced"]
    assert [c.header for c in views.columns([row], layout, headers=views.SIDE_HEADERS)] == [
        "Player", "WAR", "wRC+"
    ]  # fmt: skip
    ranked = views.columns([row | {"war": 5.0}], layout, "war")
    assert [c.header for c in ranked][1:3] == ["Total WAR ▼", "Batting WAR"]


def test_a_total_war_leaderboard_ranks_players_not_only_batters():
    heading = views.describe_leaders("Batting", "Advanced", "war", "MLB", Period(2025))
    assert heading.startswith("MLB players, Total WAR")


@pytest.mark.parametrize(
    ("value", "number_format", "shown"),
    [
        (0.331, views.THREE_PLACES, ".331"),
        (1.036, views.THREE_PLACES, "1.036"),
        (0.0, views.GAMES_BEHIND, "-"),
        (3.0, views.GAMES_BEHIND, "3"),
        (3.5, views.GAMES_BEHIND, "3.5"),
        (-4.0, views.PLUS_GAMES, "+4.0"),
        (2.0, views.PLUS_GAMES, "2.0"),
        (None, views.THREE_PLACES, None),
        (60, None, 60),
        (58.2, views.PERCENT, 58.2),  # Streamlit draws it as "58.2%"
    ],
)
def test_values_use_baseball_formats(value, number_format, shown):
    assert views.format_value(value, number_format) == shown


def test_a_traded_players_card_shows_each_team_then_a_total():
    lines = {("Batting", "Standard"): [ADAMS | {"plate_appearances": 400, "source": "lahman"}]}
    team_lines = LINES
    rows = views.card_rows(lines, team_lines, "adama001", "Batting", "Standard")
    assert [(r["teams"], r["plate_appearances"]) for r in rows] == [
        ("Alphas, Betas", 300), ("Alphas, Betas", 100), ("Total", 400)
    ]  # fmt: skip
    one_team = {("Batting", "Standard"): [SMITH_1 | {"plate_appearances": 600}]}
    assert (
        views.card_rows(one_team, team_lines, "smitj001", "Batting", "Standard")
        == (one_team["Batting", "Standard"])
    )


def test_card_tiles_show_the_headline_numbers_the_period_has_and_their_sources():
    mine = {
        ("Batting", "Standard"): [{"on_base_plus_slugging": 1.014, "source": "lahman"}],
        ("Batting", "Advanced"): [{"batter_war": 7.3, "wrc_plus": 172, "source": "retrosheet"}],
    }  # fmt: skip
    tiles = views.card_tiles(mine, "Batting")
    assert tiles == [
        ("WAR", "7.3", "Retrosheet and Statcast"), ("wRC+", "172", "Retrosheet"),
        ("OPS", "1.014", "Lahman")
    ]  # fmt: skip
    # Regression: the card's WAR had no source.
    assert views.tiles_caption(tiles) == (
        "Source: WAR from Retrosheet and Statcast; wRC+ from Retrosheet; OPS from Lahman."
    )
    pitcher = [{"pitcher_war": 6.6, "war": 6.5, "source": "retrosheet"}]
    tiles = views.card_tiles({("Pitching", "Advanced"): pitcher}, "Pitching")
    assert tiles == [("WAR", "6.6", "Retrosheet and Statcast")]
    assert views.caption(pitcher, ("pitcher_war", "fip")) == (
        "Source: Retrosheet; WAR also uses Statcast."
    )
    assert views.caption(mine["Batting", "Advanced"], ("woba",)) == "Source: Retrosheet."


def test_a_tied_division_lead_is_explained():
    rows = [
        {"league": "AL", "division": "East", "team_name": "Yankees", "is_division_leader": True,
         "tied": True},
        {"league": "AL", "division": "East", "team_name": "Blue Jays",
         "is_division_leader": True, "tied": True},
        {"league": "AL", "division": "West", "team_name": "Mariners", "is_division_leader": True,
         "tied": False},
    ]  # fmt: skip
    assert views.tie_notes(rows) == [
        "Yankees and Blue Jays are tied for the AL East lead: one wins the division and the "
        "other takes a wild-card spot."
    ]


def co_leaders(*names, division="Central", league="AL"):
    return [
        {"league": league, "division": division, "team_name": name, "is_division_leader": True,
         "tied": len(names) > 1}
        for name in names
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("names", "listed"),
    [
        (("Guardians", "Royals", "Tigers"), "Guardians, Royals and Tigers"),
        (("Guardians", "Royals", "Tigers", "Twins"), "Guardians, Royals, Tigers and Twins"),
    ],
)
def test_three_or_more_tied_leaders_are_listed(names, listed):
    # Regression: four tied teams were "A and B and C and D ... the other takes a wild-card spot".
    assert views.tie_notes(co_leaders(*names)) == [
        f"{listed} are tied for the AL Central lead: only one can win the division, and the "
        "others take wild-card spots."
    ]


def test_a_league_says_when_tied_leaders_hold_every_wild_card():
    # Regression: the AL wild-card table was missing without a reason.
    taken = "Teams tied for a division lead hold all three AL wild-card spots."
    others = co_leaders("Rangers", division="West")
    assert views.wild_cards_taken(co_leaders("A", "B", "C", "D") + others) == taken
    across = co_leaders("A", "B", "C") + co_leaders("Rangers", "Astros", division="West")
    assert views.wild_cards_taken(across) == taken
    assert views.wild_cards_taken(co_leaders("A", "B", "C") + others) is None
    assert views.wild_cards_taken(co_leaders("A") + others) is None


def test_standings_are_early_until_every_team_has_played_10_games():
    def teams(*games):
        return [{"wins": played - 1, "losses": 1} for played in games]

    assert views.early_season(teams(12, 9)) == (
        "Early season: some teams have played only 9 games."
    )
    assert views.early_season(teams(3, 1)) == "Early season: some teams have played only 1 game."
    assert views.early_season(teams(12, 10)) is None
    assert views.early_season([]) is None


def test_standings_rows_get_a_status_and_a_last_10_column():
    rows = [
        {"team_name": "B", "is_division_leader": False, "wild_card_rank": 2, "tied": True,
         "holds_wild_card": True, "last_10_wins": 6, "last_10_losses": 4},
        {"team_name": "C", "is_division_leader": False, "wild_card_rank": 1, "tied": False,
         "holds_wild_card": True, "last_10_wins": 7, "last_10_losses": 3},
        {"team_name": "A", "is_division_leader": True, "wild_card_rank": None, "tied": False,
         "holds_wild_card": False, "last_10_wins": 8, "last_10_losses": 2},
        {"team_name": "D", "is_division_leader": False, "wild_card_rank": 4, "tied": False,
         "holds_wild_card": False, "last_10_wins": 1, "last_10_losses": 9},
    ]  # fmt: skip
    shown = views.add_standings_columns(views.wild_card_order(rows))
    assert [(r["team_name"], r["status"], r["last_10"]) for r in shown] == [
        ("A", "Div", "8-2"),
        ("C", "WC1", "7-3"),
        ("B", "WC2 (tied)", "6-4"),
        ("D", "", "1-9"),
    ]


def test_the_caption_names_every_source_and_the_minimum_sits_above_the_table():
    rows = [
        {"stat": "xwoba", "role": "pitcher", "source": "savant", "counts_source": "lahman",
         "qualifying_plate_appearances": None, "qualifying_outs": 486},
    ] * 2  # fmt: skip
    assert views.caption(rows) == "Source: Statcast, via Baseball Savant; innings from Lahman."
    assert views.qualifier_line(rows) == "Qualified: 162 IP or more."


def test_a_date_range_minimum_gives_the_range_of_numbers_by_team():
    # The review found "3.1 PA per team game" alone left readers to work out the number.
    by_dates = [
        {"stat": "batting_average", "source": "retrosheet", "qualifying_plate_appearances": n}
        for n in (90, 93)
    ]
    teams = [{"qualifying_plate_appearances": n, "qualifying_outs": 3 * n} for n in (78, 87, 81)]
    assert views.caption(by_dates) == "Source: Retrosheet."
    assert views.qualifier_line(by_dates, teams) == (
        "Qualified: 3.1 PA per team game, which is 78 to 87 PA for these dates."
    )
    assert views.qualifier_line(by_dates) == "Qualified: 3.1 PA per team game."
    pitchers = [{"stat": "whip", "qualifying_outs": n} for n in (75, 78)]
    assert views.qualifier_line(pitchers, teams[:1]) == (
        "Qualified: 1 IP per team game, which is 78 IP for these dates."
    )


@pytest.mark.parametrize(
    ("stat", "role", "shown"),
    [
        ("home_runs", None, None),  # counting stats have no minimum
        ("pitcher_strikeouts", None, None),
        ("on_base_plus_slugging", None, "Qualified: 502 PA or more."),
        ("earned_run_average", None, "Qualified: 162 IP or more."),
        ("xwoba", "batter", "Qualified: 502 PA or more."),
    ],
)
def test_only_rate_stats_show_their_own_minimum(stat, role, shown):
    # Regression: HR said "Qualified: 502 PA" and pitching WAR showed both minimums.
    row = {"stat": stat, "role": role, "source": "lahman"}
    row |= {"qualifying_plate_appearances": 502, "qualifying_outs": 486}
    assert views.caption([row]) == "Source: Lahman."
    assert views.qualifier_line([row]) == shown


def test_advanced_captions_name_only_the_minimum_that_applies():
    row = {"source": "retrosheet", "counts_source": "lahman"}
    row |= {"qualifying_plate_appearances": 502, "qualifying_outs": 486}
    assert views.caption([row | {"stat": "war"}]) == (
        "Source: Retrosheet; PA and innings from Lahman."
    )
    assert views.qualifier_line([row | {"stat": "pitcher_war"}]) is None
    assert views.caption([row | {"stat": "fip"}], ("fip", "innings_pitched")) == (
        "Source: Retrosheet; innings from Lahman."
    )
    assert views.qualifier_line([row | {"stat": "fip"}]) == "Qualified: 162 IP or more."
    assert views.innings(163) == "54.1"


def test_quick_periods_offer_months_halves_and_recent_days_inside_the_loaded_games():
    choices = views.quick_periods(FIRST, LAST, (date(2025, 7, 13), date(2025, 7, 18)))
    assert list(choices)[:7] == [
        "March", "April", "May", "June", "July", "August", "September"
    ]  # fmt: skip
    assert choices["March"] == (FIRST, date(2025, 3, 31))  # starts at the first game
    assert choices["June"] == (date(2025, 6, 1), date(2025, 6, 30))
    assert choices["September"] == (date(2025, 9, 1), LAST)  # ends at the last game
    assert choices["First half (through Jul 13)"] == (FIRST, date(2025, 7, 13))
    assert choices["Second half (Jul 18 on)"] == (date(2025, 7, 18), LAST)
    # Recent days count back from the last loaded game, never from today.
    assert choices["Last 7 days"] == (date(2025, 9, 22), LAST)
    assert choices["Last 30 days"] == (date(2025, 8, 30), LAST)
    short = views.quick_periods(date(2025, 12, 20), date(2026, 1, 5))  # no break: no halves
    assert list(short) == ["December", "January", "Last 7 days", "Last 14 days", "Last 30 days"]
    assert short["Last 30 days"] == (date(2025, 12, 20), date(2026, 1, 5))


def test_the_date_note_says_how_typing_works_and_which_dates_are_allowed():
    note = views.date_note(FIRST, LAST)
    assert "press Escape or click away" in note
    assert note.endswith("Games run from Mar 18 to Sep 28, 2025.")


def test_a_teams_minimum_and_toggle_label_come_from_its_games():
    minimums = [
        {"team_id": "AAA", "qualifying_plate_appearances": 84, "qualifying_outs": 81},
        {"team_id": "BBB", "qualifying_plate_appearances": 502, "qualifying_outs": 486},
    ]
    assert views.team_minimum(minimums, "AAA", "Batting") == 84
    assert views.team_minimum(minimums, "BBB", "Pitching") == 486
    assert views.team_minimum(minimums, "CCC", "Batting") is None
    assert views.qualified_label(84, "Batting") == "Qualified only: 84+ PA"
    assert views.qualified_label(82, "Pitching") == "Qualified only: 27.1+ IP"


def test_qualified_only_keeps_players_who_reached_the_minimum_for_that_team():
    team_lines = {
        ("Batting", "Standard"): [
            {"player_id": "regular1", "team_id": "AAA", "plate_appearances": 90},
            {"player_id": "bench001", "team_id": "AAA", "plate_appearances": 27},
            {"player_id": "traded01", "team_id": "AAA", "plate_appearances": 40},
            {"player_id": "traded01", "team_id": "BBB", "plate_appearances": 60},
        ],
    }
    advanced = [{"player_id": p} for p in ("regular1", "bench001", "traded01")]
    kept = views.qualified_only(advanced, team_lines, "AAA", "Batting", 84)
    assert kept == [{"player_id": "regular1"}]  # 40 PA for this team is short, whatever else


def test_team_tiles_over_a_date_range_say_they_rank_only_those_dates():
    rows = [
        {"team_id": "AAA", "league": "NL", "division": "Central", "wins": 15, "losses": 11,
         "winning_percentage": 0.577, "games_behind": 3.5},
    ]  # fmt: skip
    labels = [label for label, _ in views.team_summary(rows, "AAA", race=False)]
    assert labels == ["Record", "NL Central (period)", "GB (period)"]
    assert views.stat_help("GB (period)") == views.column_help("games_behind")
    # Regression: str.capitalize() turned "Jun 1 to Jun 30" into "Jun 1 to jun 30".
    assert views.sentence("jun 1 to Jun 30, 2025") == "Jun 1 to Jun 30, 2025"


def test_caption_sentences_each_end_with_a_period():
    # Regression: "Source: Retrosheet Ties are shown..." had no period between sentences.
    assert views.join_caption("Source: Retrosheet.", "Ties are shown as ties", "") == (
        "Source: Retrosheet. Ties are shown as ties."
    )


# ---- The page -----------------------------------------------------------------------------


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    """A small database file: two teams, two games and one batter."""
    path = tmp_path / "saber.duckdb"
    with connect(path) as con:
        create_raw_tables(con)
        run_transforms(con)
        insert(con, "dim_players", {"player_id": "batta001", "player_name": "Ann Batter"})
        add_team(con, 2025, "AAA", "Alphas")
        add_team(con, 2025, "BBB", "Betas")
        add_game(con, "AAA202504010", date(2025, 4, 1), "AAA", "BBB", home_won=True)
        add_game(con, "BBB202509280", date(2025, 9, 28), "BBB", "AAA", home_won=True)
        lahman_batting(con, 2025, "AAA", 1, league="AL", home_runs=12)
        build_season_tables(con)
    monkeypatch.setenv("SABER_DB_PATH", str(path))
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path / "data"))  # saved chats go here
    return path


def page(view: str = "Standings") -> AppTest:
    """The page open on Ask, Glossary or one Explore view: only the open tab and view are drawn."""
    app = AppTest.from_file(str(APP), default_timeout=30)
    return open_tab(app, view)


def open_tab(app: AppTest, view: str) -> AppTest:
    app.session_state["main_tab"] = view if view in ("Ask", "Glossary") else "Explore"
    if view not in ("Ask", "Glossary"):
        app.session_state["explore_view"] = view
    return app.run()


def period_bar(app: AppTest) -> str:
    """The folded period bar's label, which names the period."""
    return next(e.label for e in app.expander if "change the season or dates" in e.label)


@pytest.mark.parametrize("view", ["Ask", "Standings", "Glossary"])
def test_the_required_source_credits_are_on_every_page(db_path, view):
    shown = [caption.value for caption in page(view).caption]
    assert any(views.RETROSHEET_NOTICE in text and "SABR" in text for text in shown)
    assert views.RETROSHEET_NOTICE in (Path(__file__).parents[1] / "README.md").read_text(
        encoding="utf-8"
    )


def test_the_page_draws_every_tab_from_a_loaded_database(db_path):
    app = page()
    assert not app.exception
    assert app.selectbox(key="season").value == 2025  # the latest loaded season
    labels = [tab.label for tab in app.tabs]
    main_tabs = ("Ask", "Explore", "Glossary")  # in page order, with Explore's own tabs between
    assert [label for label in labels if label in main_tabs] == list(main_tabs)
    assert list(app.button_group(key="explore_view").options) == [
        "Standings", "Leaders", "Teams", "Players"
    ]  # fmt: skip
    assert {"Division", "League", "MLB"} <= set(labels)
    assert any("AL East" in text.value for text in app.markdown)
    assert any("Source: Retrosheet" in caption.value for caption in app.caption)
    assert period_bar(app) == "2025 season · change the season or dates"

    open_tab(app, "Players").selectbox(key="player").select("batta001").run()
    assert not app.exception
    assert any("Ann Batter" in text.value for text in app.markdown)
    assert any("Batter ·" in caption.value for caption in app.caption)


def test_a_player_card_stacks_its_tables(db_path):
    app = page("Players")
    app.selectbox(key="player").select("batta001").run()
    headings = [text.value for text in app.markdown]
    assert [h for h in headings if h in {"**Standard**", "**Advanced**", "**Statcast**"}] == [
        "**Standard**", "**Advanced**", "**Statcast**"
    ]  # fmt: skip
    assert not app.exception


def full_lines(con, period, *, by_team=False):
    """Every table for one pitcher who also batted, split between two teams when by_team.

    Like the metrics, only a whole season's rows have a season of their own.
    """
    stats = {
        ("Pitching", "Standard"): {"outs_pitched": 30, "innings_pitched": "10", "games": 2},
        ("Pitching", "Advanced"): {"outs_pitched": 30, "fip": 3.1, "pitcher_war": 0.4},
        ("Pitching", "Statcast"): {"pitches": 90, "xwoba": 0.3},
        ("Batting", "Standard"): {"plate_appearances": 4, "home_runs": 1},
    }
    who = {"player_id": "batta001", "player_name": "Ann Batter", "source": "lahman"}
    if not period.by_dates:
        who["season"] = period.season
    teams = [("AAA", "Alphas"), ("BBB", "Betas")] if by_team else [(None, "Alphas, Betas")]
    return {
        kind: [who | line | {"team_id": code, "teams": name} for code, name in teams]
        for kind, line in stats.items()
    }


@pytest.mark.parametrize("by_dates", [False, True])
def test_every_table_on_a_player_card_starts_with_the_season(db_path, monkeypatch, by_dates):
    monkeypatch.setattr(views, "player_lines", full_lines)
    monkeypatch.setattr(views, "team_lines", partial(full_lines, by_team=True))
    monkeypatch.setattr(views, "roles", lambda con, season: {"batta001": "pitcher"})
    app = page("Players")
    if by_dates:
        app = pick_dates(app, date(2025, 4, 1), date(2025, 4, 30))
    app.selectbox(key="player").select("batta001").run()
    assert not app.exception
    assert [e.label for e in app.expander if e.label.startswith("Also")] == ["Also batted"]
    assert [list(frame.proto.column_order)[0] for frame in app.dataframe] == ["season"] * 4
    # A traded player's season repeats on each team's row and the total.
    assert [list(frame.value["season"]) for frame in app.dataframe] == [[2025] * 3] * 3 + [[2025]]
    for frame in app.dataframe:  # reads 2025, not 2,025
        season = json.loads(frame.proto.columns)["season"]
        assert (season["label"], season["type_config"]["format"]) == ("Season", "%d")


def test_team_and_leader_tables_have_no_season_column(db_path):
    app = page("Teams")
    app.selectbox(key="team").select("AAA").run()
    shown = [list(frame.proto.column_order) for frame in app.dataframe]
    shown += [list(frame.proto.column_order) for frame in open_tab(app, "Leaders").dataframe]
    assert len(shown) >= 2
    assert not any("season" in names for names in shown)


def test_a_date_range_has_no_division_or_wild_card_labels(db_path):
    app = page()
    assert any(caption.value == "Division leaders" for caption in app.caption)
    app.selectbox(key="period_kind").set_value("Date range").run()
    app.date_input(key="start_box").set_value(date(2025, 4, 1)).run()
    assert not any(caption.value == "Division leaders" for caption in app.caption)
    assert not app.exception


def test_the_date_slider_and_date_boxes_stay_in_sync(db_path):
    app = page()
    app.selectbox(key="period_kind").set_value("Season as of").run()
    app.slider(key="as_of_slider").set_value(date(2025, 6, 1)).run()
    assert app.date_input(key="as_of_box").value == date(2025, 6, 1)
    assert period_bar(app).startswith("2025 season through Jun 1")

    app.selectbox(key="period_kind").set_value("Date range").run()
    app.date_input(key="start_box").set_value(date(2025, 5, 1)).run()
    assert app.slider(key="range_slider").value == (date(2025, 5, 1), date(2025, 9, 28))
    app.date_input(key="end_box").set_value(date(2025, 4, 20)).run()  # before the start
    assert app.slider(key="range_slider").value == (date(2025, 4, 20), date(2025, 4, 20))
    assert not app.exception


def test_changing_the_period_keeps_the_leaderboard_choices(db_path):
    # Regression: picking dates used to stop the page, which reset the tabs and the controls.
    app = page("Leaders")
    app.selectbox(key="leaders_side").set_value("Pitching").run()
    app.selectbox(key="leaders_league").select("AL").run()
    app.selectbox(key="period_kind").set_value("Date range").run()
    app.date_input(key="start_box").set_value(date(2025, 5, 1)).run()
    assert not app.exception
    assert app.selectbox(key="leaders_side").value == "Pitching"
    assert app.selectbox(key="leaders_league").value == "AL"
    assert any("AL pitchers, ERA, May 1 to Sep 28, 2025" in t.value for t in app.markdown)


def test_dates_survive_switching_to_another_period_and_back(db_path):
    # Regression: a hidden date control lost its value, so the slider and boxes went back to
    # the whole season while the heading and the data still used the picked dates.
    app = page()
    app.selectbox(key="period_kind").set_value("Date range").run()
    app.date_input(key="start_box").set_value(date(2025, 5, 1)).run()
    app.date_input(key="end_box").set_value(date(2025, 5, 2)).run()
    app.selectbox(key="period_kind").set_value("Season as of").run()
    app.slider(key="as_of_slider").set_value(date(2025, 7, 31)).run()
    app.selectbox(key="period_kind").set_value("Whole season").run()
    app.selectbox(key="period_kind").set_value("Date range").run()
    assert app.slider(key="range_slider").value == (date(2025, 5, 1), date(2025, 5, 2))
    assert app.date_input(key="start_box").value == date(2025, 5, 1)
    assert period_bar(app).startswith("May 1 to May 2, 2025")
    app.selectbox(key="period_kind").set_value("Season as of").run()
    assert app.slider(key="as_of_slider").value == date(2025, 7, 31)
    assert app.date_input(key="as_of_box").value == date(2025, 7, 31)
    assert not app.exception


def test_choices_survive_while_their_control_is_hidden(db_path):
    # Regression: picking Advanced hid the League box, which reset it to MLB.
    app = page("Leaders")
    app.selectbox(key="leaders_league").select("NL").run()
    app.selectbox(key="leaders_category").set_value("Advanced").run()
    app.selectbox(key="leaders_category").set_value("Standard").run()
    assert app.selectbox(key="leaders_league").value == "NL"
    # A period with no games hides the team picker; coming back reset the team and the type.
    open_tab(app, "Teams").selectbox(key="team").select("BBB").run()
    app.selectbox(key="team_category").set_value("Advanced").run()
    app.selectbox(key="period_kind").set_value("Date range").run()
    app.date_input(key="start_box").set_value(date(2025, 5, 1)).run()
    app.date_input(key="end_box").set_value(date(2025, 5, 2)).run()
    assert any("No games were played" in info.value for info in app.info)
    app.selectbox(key="period_kind").set_value("Whole season").run()
    assert app.selectbox(key="team").value == "BBB"
    assert app.selectbox(key="team_category").value == "Advanced"
    assert not app.exception


def pick_dates(app: AppTest, start: date, end: date) -> AppTest:
    app.selectbox(key="period_kind").set_value("Date range").run()
    app.date_input(key="start_box").set_value(start).run()
    return app.date_input(key="end_box").set_value(end).run()


@pytest.mark.parametrize("view", ["Standings", "Leaders", "Teams", "Players"])
def test_every_view_says_the_same_when_no_games_were_played(db_path, view):
    # Regression: each view worded it differently, and Players offered buttons that did nothing.
    app = pick_dates(page(view), date(2025, 5, 1), date(2025, 5, 2))
    assert [info.value for info in app.info] == [
        "No games were played from May 1 to May 2, 2025. Pick other dates."
    ]
    assert not app.dataframe
    assert not [b for b in app.button if b.key.startswith("top_player|")]
    assert not {"team", "player"} & {box.key for box in app.selectbox}
    app.date_input(key="start_box").set_value(date(2025, 4, 1)).run()  # the bar still works
    assert not any("No games were played" in info.value for info in app.info)
    assert not app.exception


def test_leaders_keep_their_own_message_when_there_were_games(db_path):
    app = pick_dates(page("Leaders"), date(2025, 4, 1), date(2025, 4, 2))
    assert [info.value for info in app.info] == ["No rows for this choice."]


def test_standings_for_a_date_range_say_they_are_not_the_season_standings(db_path):
    only = "Records for Apr 1 to Apr 30, 2025 only, not the season standings."
    app = page("Players")
    app.selectbox(key="quick_period").select("April").run()
    assert only not in [info.value for info in app.info]
    open_tab(app, "Standings")
    assert only in [info.value for info in app.info]
    app.selectbox(key="period_kind").set_value("Season as of").run()  # these are real standings
    assert not any("not the season standings" in info.value for info in app.info)
    assert any(info.value.startswith("Early season") for info in app.info)  # 2 games each
    assert app.button(key="whole_season")
    assert not app.exception


@pytest.mark.parametrize("view", ["Standings", "Leaders", "Teams", "Players"])
def test_one_click_goes_back_to_the_whole_season(db_path, view):
    app = page(view)
    assert not [b for b in app.button if b.key == "whole_season"]
    app.selectbox(key="quick_period").select("April").run()
    app.button(key="whole_season").click().run()
    assert period_bar(app).startswith("2025 season ·")
    assert app.selectbox(key="period_kind").value == "Whole season"
    assert app.selectbox(key="quick_period").value is None
    assert not [b for b in app.button if b.key == "whole_season"]
    assert not app.exception


def test_the_note_above_the_standings_never_moves_the_tabs(db_path):
    # A moved tab row is drawn afresh in the browser, which went back to Division.
    def path_to(block, tab):
        for index, child in getattr(block, "children", {}).items():
            if child is tab:
                return [index]
            if found := path_to(child, tab):
                return [index, *found]
        return None

    def place(app):
        return path_to(app.main, next(tab for tab in app.tabs if tab.label == "Division"))

    app = page()
    assert any(info.value.startswith("Early season") for info in app.info)
    with_early_note = place(app)
    assert with_early_note
    with connect(db_path) as con:
        for day in range(1, 11):
            add_game(con, f"AAA202506{day:02}0", date(2025, 6, day), "AAA", "BBB", home_won=True)
    app = page()
    assert not app.info
    assert place(app) == with_early_note


def test_only_the_mlb_table_has_a_fixed_height(db_path, monkeypatch):
    # Regression: 30 rows ran past the screen, and the column names scrolled away.
    heights = {}
    draw = st.dataframe

    def dataframe(*args, **kwargs):
        heights[kwargs["key"].split("|")[1]] = kwargs["height"]
        return draw(*args, **kwargs)

    monkeypatch.setattr(st, "dataframe", dataframe)
    assert not page().exception
    assert heights.pop("MLB") == 600
    assert heights and set(heights.values()) == {"content"}


def test_the_top_box_offers_only_valid_sizes(db_path):
    # Regression: typing 500 left the box red at 500 while the table kept showing 10.
    app = page("Leaders")
    top = app.selectbox(key="leaders_top")
    assert (top.value, tuple(top.options)) == (10, ("5", "10", "25", "50", "100"))
    top.select(25).run()
    assert not app.exception


def test_war_leaders_take_a_league(db_path):
    app = page("Leaders")
    app.selectbox(key="leaders_category").set_value("Advanced").run()
    assert app.selectbox(key="leaders_stat_Batting_Advanced").value == "war"
    app.selectbox(key="leaders_league").select("AL").run()
    assert not app.exception


def test_the_page_says_when_there_is_no_database(tmp_path, monkeypatch):
    monkeypatch.setenv("SABER_DB_PATH", str(tmp_path / "missing.duckdb"))
    assert "saber load" in page().error[0].value


# ---- Glossary -----------------------------------------------------------------------------


def test_column_tooltips_and_headline_tooltips_come_from_the_glossary():
    assert views.column_help("wrc_plus").startswith("**Weighted runs created plus**")
    assert views.column_help("player_name") is None
    assert views.stat_help("OPS") == views.column_help("on_base_plus_slugging")
    assert views.stat_help("WAR") == views.column_help("war")
    assert views.stat_help("Total WAR") == views.column_help("war")


def test_tooltips_leave_what_is_good_or_better_to_the_glossary():
    glossary_text = "\n".join(text for _, text in views.glossary_sections())
    stats = [entry for entry in glossary.entries() if not entry.agent_only]
    assert stats
    for entry in stats:
        for key in entry.keys:
            assert views.column_help(key) == f"**{entry.name}**\n\n{entry.means}"
        if entry.good:
            assert f"*Good:* {entry.good}" in glossary_text
        if entry.better:
            assert f"*Better:* {entry.better}." in glossary_text
    era = next(line for line in glossary_text.splitlines() if line.startswith("- **ERA**"))
    assert "*Better:* lower. *Source:*" in era


@pytest.mark.parametrize("view", ["Standings", "Leaders", "Teams", "Players"])
def test_no_view_has_a_button_that_explains_every_column(db_path, view):
    # The owner removed "What do these columns mean?": tooltips and the Glossary cover it.
    app = page(view)
    if view in ("Teams", "Players"):
        key, pick = ("team", "AAA") if view == "Teams" else ("player", "batta001")
        app.selectbox(key=key).select(pick).run()
    assert app.dataframe and any("Source:" in caption.value for caption in app.caption)
    assert not [block for block in app.main if block.type == "popover"]
    assert not app.exception


def test_the_glossary_tab_shows_every_group_but_the_agents_terms(db_path):
    groups = [group for group, _ in views.glossary_sections()]
    assert groups[0] == "Batting: Standard" and "Terms" not in groups
    app = page("Glossary")
    assert any("Weighted runs created plus" in text.value for text in app.markdown)
    assert any("[Batting: Standard](#batting-standard)" in text.value for text in app.markdown)
    assert not app.expander  # no period bar: the glossary has no period
    assert not app.exception


# ---- Code changes reach a running server ----------------------------------------------------


@pytest.fixture
def saber_modules():
    """Put sys.modules' saber entries back as they were after the test, and keep them loaded."""
    before = {name: m for name, m in sys.modules.items() if name.split(".")[0] == "saber"}
    for module in before.values():  # loaded long ago: never stale during these tests
        setattr(module, reload.STAMP, float("inf"))
    yield before
    for name in [name for name in sys.modules if name.split(".")[0] == "saber"]:
        del sys.modules[name]
    sys.modules.update(before)
    for module in before.values():
        delattr(module, reload.STAMP)


def test_a_running_server_drops_saber_modules_older_than_their_files(db_path, saber_modules):
    # Regression: Streamlit kept a saber.metrics loaded before PR #33 while it reloaded
    # views.py, and the new views called the old metrics: "standings() got an unexpected
    # keyword argument 'group_by'".
    stale = types.ModuleType("saber.metrics")
    stale.__dict__.update(metrics.__dict__)
    stale.standings = lambda con, start_date, end_date: []  # the signature before PR #33
    setattr(stale, reload.STAMP, 0.0)  # loaded before the files last changed
    sys.modules["saber.metrics"] = stale
    sys.modules["saber"].metrics = stale
    for name in ("saber.app", "saber.app.views"):  # what Streamlit reloads on its own
        del sys.modules[name]
    app = page()
    assert not app.exception
    assert sys.modules["saber.metrics"] is not stale
    assert any("AL East" in text.value for text in app.markdown)


def test_modules_are_dropped_only_when_a_file_is_newer(tmp_path, monkeypatch):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text("")
    for name in ("fakepkg", "fakepkg.a", "fakepkgx"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    version = reload.forget_changed_modules("fakepkg", tmp_path, ())
    assert version == reload.code_version(tmp_path) > 0
    reload.stamp_modules(version, "fakepkg")
    assert getattr(sys.modules["fakepkg.a"], reload.STAMP) == version
    assert not hasattr(sys.modules["fakepkgx"], reload.STAMP)  # another package

    assert reload.forget_changed_modules("fakepkg", tmp_path, ()) == version
    assert "fakepkg.a" in sys.modules  # nothing changed, nothing dropped

    os.utime(tmp_path / "pkg" / "a.py", (version + 60, version + 60))
    assert reload.forget_changed_modules("fakepkg", tmp_path, ()) == version + 60
    assert "fakepkg" not in sys.modules and "fakepkg.a" not in sys.modules
    assert "fakepkgx" in sys.modules
    assert reload.code_version(tmp_path / "empty") == 0.0


def test_a_change_to_the_metric_sql_counts_as_a_code_change(tmp_path):
    # Regression: only .py files were watched, so an edited metric query kept old cached rows.
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text("")
    (tmp_path / "sql").mkdir()
    (tmp_path / "sql" / "01_x.sql").write_text("select 1")
    before = reload.code_version(tmp_path / "pkg", ((tmp_path / "sql", "*.sql"),))
    os.utime(tmp_path / "sql" / "01_x.sql", (before + 60, before + 60))
    assert reload.code_version(tmp_path / "pkg", ((tmp_path / "sql", "*.sql"),)) == before + 60
    assert reload.code_version(tmp_path / "pkg") < before + 60
    assert (reload.REPO_DIR / "sql" / "metrics", "*.sql") in reload.WATCHED
    assert (reload.REPO_DIR / "context", "glossary.md") in reload.WATCHED  # tooltips' text


def test_cached_results_are_dropped_when_the_code_changes(db_path, saber_modules, monkeypatch):
    # Regression: the cache was keyed on the database alone, so after the saber code changed
    # the page kept showing rows the old code made.
    st.cache_data.clear()
    seen = []
    real_seasons = views.seasons

    def seasons(con):
        seen.append(1)
        return real_seasons(con)

    monkeypatch.setattr(views, "seasons", seasons)
    monkeypatch.setattr(reload, "code_version", lambda folder=None, watched=(): 1.0)
    app = page()
    app.run()
    assert len(seen) == 1  # the second run used the cache
    monkeypatch.setattr(reload, "code_version", lambda folder=None, watched=(): 2.0)
    app.run()
    assert len(seen) == 2
    assert not app.exception


def test_ticking_a_row_opens_that_player_and_remembers_where_from():
    state = {"leaders_table": {"selection": {"rows": [1], "columns": []}}, "main_tab": "Leaders"}
    assert views.picked_row(state, "leaders_table") == 1
    views.show_player(state, "bbb", ("Leaders", "Leaders"))
    assert (state["player"], state["main_tab"], state["explore_view"]) == (
        "bbb", "Explore", "Players"
    )  # fmt: skip
    assert state["came_from"] == ("Leaders", "Leaders")
    state["leaders_table"]["selection"]["rows"] = []  # a click that unticked the row
    assert views.picked_row(state, "leaders_table") is None


def test_back_returns_to_the_tab_the_card_was_opened_from():
    state = {"explore_view": "Players", "came_from": ("Teams", "Chicago Cubs")}
    views.go_back(state)
    assert state == {"main_tab": "Explore", "explore_view": "Teams"}
    views.go_back(state)  # nothing to go back to
    assert state == {"main_tab": "Explore", "explore_view": "Teams"}


def test_opening_a_card_or_team_clears_every_tick():
    # Regression: after a card opened, the tick stayed on its row, and after the stat changed
    # it sat on another player, because a tick follows the row position.
    state: dict = {}
    key = views.table_key(state, "leaders_table", "home_runs", MAY)
    assert key != views.table_key(state, "leaders_table", "stolen_bases", MAY)
    assert key != views.table_key(state, "leaders_table", "home_runs", Period(2025))
    views.show_player(state, "aaa")
    assert views.table_key(state, "leaders_table", "home_runs", MAY) != key
    key = views.table_key(state, "standings", "AL", MAY)
    views.show_team(state, "CHN")
    assert (state["team"], state["explore_view"]) == ("CHN", "Teams")
    assert views.table_key(state, "standings", "AL", MAY) != key


def test_a_cards_team_buttons_list_its_teams_busiest_first():
    team_lines = {
        ("Batting", "Standard"): [
            {"player_id": "adama001", "team_id": "AAA", "teams": "Alphas", "plate_appearances": 50},
            {"player_id": "adama001", "team_id": "BBB", "teams": "Betas", "plate_appearances": 300},
            {"player_id": "other001", "team_id": "CCC", "teams": "Gammas", "plate_appearances": 9},
        ],
        ("Pitching", "Standard"): [
            {"player_id": "adama001", "team_id": "AAA", "teams": "Alphas", "outs_pitched": 3,
             "games": 1},
        ],
    }  # fmt: skip
    assert views.player_teams(team_lines, "adama001") == [
        {"team_id": "BBB", "team_name": "Betas"},
        {"team_id": "AAA", "team_name": "Alphas"},
    ]
    assert views.player_teams(team_lines, "nobody01") == []
    standings = [{"team_id": "AAA", "team_name": "Alphas"}, {"team_id": "BBB", "team_name": None}]
    assert [views.team_name(standings, t) for t in ("AAA", "BBB", "ZZZ")] == [
        "Alphas", "BBB", "ZZZ"
    ]  # fmt: skip


def test_tables_say_truthfully_how_to_open_a_player_or_team(db_path):
    app = page("Leaders")
    assert {frame.key.split("|")[0] for frame in app.dataframe} == {"leaders_table"}
    ticks = [c.value for c in app.caption if "Tick the box" in c.value]
    assert ticks == ["Tick the box at the left of a row to open that player's card."]
    # Above the heading: right above the table, its toolbar covers the line on a phone.
    drawn = [getattr(item, "value", "") for item in app.main]
    assert drawn.index(ticks[0]) < drawn.index("**MLB batters, HR, 2025 season**")
    app = open_tab(app, "Standings")
    assert {frame.key.split("|")[0] for frame in app.dataframe} == {"standings"}
    ticks = [c.value for c in app.caption if "Tick the box" in c.value]
    assert ticks == ["Tick the box at the left of a row to open that team's page."]  # once
    assert not app.exception


@pytest.fixture
def tickable(monkeypatch):
    """Draw each table that opens something as a button that ticks its first row.

    AppTest can't tick a row, so the button stores the tick and calls the table's own callback.
    """

    def dataframe(*args, key=None, on_select="ignore", **kwargs):
        def tick():
            st.session_state[key] = {"selection": {"rows": [0], "columns": []}}
            on_select()

        if callable(on_select):
            st.button("Tick the first row", key=f"tick|{key}", on_click=tick)

    monkeypatch.setattr(st, "dataframe", dataframe)


def tick_first_row(app: AppTest) -> AppTest:
    return next(b for b in app.button if b.key.startswith("tick|")).click().run()


def test_ticking_a_standings_row_opens_the_team_for_the_same_dates(db_path, tickable):
    app = page()
    app.selectbox(key="quick_period").select("April").run()
    tick_first_row(app)
    assert app.session_state["explore_view"] == "Teams"
    assert app.selectbox(key="team").value == "AAA"  # won April's only game
    assert period_bar(app).startswith("Apr 1 to Apr 30, 2025")
    assert not app.exception


@pytest.mark.parametrize("view", ["Leaders", "Teams"])
def test_ticking_a_player_opens_the_card_and_back_returns(db_path, tickable, view):
    app = page(view)
    if view == "Teams":
        app.selectbox(key="team").select("AAA").run()
    tick_first_row(app)
    assert app.session_state["explore_view"] == "Players"
    assert app.selectbox(key="player").value == "batta001"
    assert any("Ann Batter" in text.value for text in app.markdown)
    app.button(key="card_back").click().run()
    assert app.session_state["explore_view"] == view
    assert not app.exception


def test_tables_have_no_extra_pickers(db_path):
    period = {"season", "period_kind", "quick_period"}
    app = page()
    assert {box.key for box in app.selectbox} == period
    app = open_tab(app, "Teams")
    app.selectbox(key="team").select("AAA").run()
    assert app.dataframe
    assert {box.key for box in app.selectbox} == period | {"team", "team_side", "team_category"}


def test_the_choices_are_dropdowns_that_cannot_be_emptied(db_path):
    app = page("Leaders")
    assert not app.radio
    assert [box.label for box in app.selectbox] == [
        "Season", "Period", "Quick dates", "Stats", "Type", "Stat", "League", "Top"
    ]  # fmt: skip
    for key, first in (
        ("period_kind", "Whole season"),
        ("leaders_side", "Batting"),
        ("leaders_category", "Standard"),
    ):
        box = app.selectbox(key=key)
        # A dropdown that starts on a choice has no clear button; `required` would add a label.
        assert (box.value, box.proto.HasField("default")) == (first, True)
        assert not box.proto.required
    help_text = app.selectbox(key="leaders_category").help
    assert all(f"**{category}:**" in help_text for category in views.CATEGORIES)
    assert not app.exception


def test_a_quick_period_fills_the_date_range_until_dates_are_changed_by_hand(db_path):
    app = page("Leaders")
    quick = app.selectbox(key="quick_period")
    assert "April" in quick.options and not any("half" in o for o in quick.options)
    quick.select("April").run()
    assert app.selectbox(key="period_kind").value == "Date range"
    assert app.slider(key="range_slider").value == (date(2025, 4, 1), date(2025, 4, 30))
    assert any("Apr 1 to Apr 30, 2025" in text.value for text in app.markdown)
    assert any("press Escape or click away" in c.value for c in app.caption)
    app.date_input(key="end_box").set_value(date(2025, 4, 20)).run()
    assert app.selectbox(key="quick_period").value is None  # no longer April
    app.selectbox(key="quick_period").select("Last 7 days").run()
    app.selectbox(key="period_kind").set_value("Whole season").run()
    assert app.selectbox(key="quick_period").value is None
    assert not app.exception


def test_the_teams_toggle_shows_the_minimum_and_hides_players_below_it(db_path):
    app = page("Teams")
    app.selectbox(key="team").select("AAA").run()
    toggle = app.toggle(key="team_qualified")
    assert (toggle.label, toggle.value) == ("Qualified only: 6+ PA", False)  # 2 games x 3.1
    assert not any("No rows" in info.value for info in app.info)
    toggle.set_value(True).run()  # Ann Batter has 5 PA
    assert any("No rows" in info.value for info in app.info)
    assert not app.exception


@pytest.mark.parametrize("visit", ["Ask", "Glossary"])
@pytest.mark.parametrize("view", ["Leaders", "Teams", "Players"])
def test_explore_reopens_on_the_view_you_left(db_path, view, visit):
    # Regression: the view was forgotten during a visit to Ask, so Explore opened on Standings.
    app = page()
    app.selectbox(key="quick_period").select("April").run()
    app.button_group(key="explore_view").set_value(view).run()
    if view == "Teams":
        app.selectbox(key="team").select("AAA").run()
    app.session_state["main_tab"] = visit
    app.run()
    app.session_state["main_tab"] = "Explore"
    app.run()
    assert app.button_group(key="explore_view").value == view
    assert "Apr 1 to Apr 30, 2025" in period_bar(app)
    if view == "Teams":
        assert app.selectbox(key="team").value == "AAA"
    assert not app.exception
    assert page().button_group(key="explore_view").value == "Standings"  # a new session


def test_teams_waits_for_a_pick_and_a_cards_team_button_opens_it(db_path):
    app = page("Teams")
    assert app.selectbox(key="team").value is None  # not the first team alphabetically
    assert not app.exception
    app = page("Players")
    app.selectbox(key="player").select("batta001").run()
    assert not [b for b in app.button if b.key == "card_back"]  # not opened from a table
    app.button(key="card_team|AAA").click().run()
    assert app.session_state["explore_view"] == "Teams"
    assert app.selectbox(key="team").value == "AAA"
    assert not app.exception


def test_a_teams_summary_gives_its_record_place_and_runs():
    rows = [
        {"team_id": "AAA", "league": "NL", "division": "West", "wins": 93, "losses": 69,
         "winning_percentage": 0.574, "games_behind": 0.0, "runs_scored": 800,
         "runs_allowed": 700, "run_differential": 100},
        {"team_id": "BBB", "league": "NL", "division": "West", "wins": 80, "losses": 82,
         "winning_percentage": 0.494, "games_behind": 13.0, "runs_scored": 791,
         "runs_allowed": 785, "run_differential": 6},
    ]  # fmt: skip
    assert views.team_summary(rows, "BBB") == [
        ("Record", "80-82"), ("NL West", "2nd"), ("GB", "13"),
        ("RS", "791"), ("RA", "785"), ("Diff", "+6"),
    ]  # fmt: skip
    assert views.team_summary(rows, "CCC") == []
    assert [views.ordinal(n) for n in (1, 2, 3, 4, 11, 21)] == [
        "1st",
        "2nd",
        "3rd",
        "4th",
        "11th",
        "21st",
    ]
    assert views.stat_help("RA") == views.column_help("runs_allowed")


def test_captions_credit_only_the_counts_a_table_shows():
    # Regression: a team's Advanced table said "PA and innings from Lahman" but shows neither.
    row = {"source": "retrosheet", "counts_source": "lahman"}
    assert views.caption([row], ("batter_war", "woba")) == (
        "Source: Retrosheet; WAR also uses Statcast."
    )
    assert views.caption([row], ("fip", "earned_run_average")) == (
        "Source: Retrosheet; ERA from Lahman."
    )


def test_tables_show_team_codes_and_captions_name_what_came_from_the_totals():
    row = {"player_name": "Eugenio Suarez", "teams": "Arizona, Seattle", "team_codes": "ARI, SEA"}
    shown = views.columns([row], ())
    assert views.display_rows([row], shown) == [
        {"player_name": "Eugenio Suarez", "teams": "ARI, SEA"}
    ]
    pitching = [{"source": "retrosheet", "counts_source": "lahman", "stat": "fip"}]
    assert views.caption(pitching, ("fip", "earned_run_average", "innings_pitched")) == (
        "Source: Retrosheet; ERA and innings from Lahman."
    )


def test_player_and_team_pickers_can_be_searched_by_code():
    lines = {("Batting", "Standard"): [ADAMS | {"team_codes": "AAA, BBB"}]}
    assert views.players(lines) == [("adama001", "Ann Adams (AAA, BBB)")]
    standings = [{"team_id": "ANA", "team_name": "Los Angeles Angels", "team_code": "LAA"}]
    assert views.teams(standings) == [("ANA", "Los Angeles Angels (LAA)")]


def test_league_standings_split_at_the_wild_card_line():
    rows = [
        {"team_name": "A", "is_division_leader": True, "holds_wild_card": False,
         "wild_card_rank": None},
        {"team_name": "C", "is_division_leader": False, "holds_wild_card": False,
         "wild_card_rank": 4},
        {"team_name": "B", "is_division_leader": False, "holds_wild_card": True,
         "wild_card_rank": 1},
    ]  # fmt: skip
    groups = [
        (title, [r["team_name"] for r in part]) for title, part in views.wild_card_groups(rows)
    ]
    assert groups == [
        ("Division leaders", ["A"]), ("Wild cards", ["B"]), ("Chasing a wild card", ["C"])
    ]  # fmt: skip


def test_glossary_links_use_the_headings_anchors():
    assert views.anchor("Batting: Standard") == "batting-standard"
    assert views.anchor("Statcast (ball tracking)") == "statcast-ball-tracking"


def test_the_page_says_what_it_is_and_how_current(db_path):
    app = page()
    line = next(c.value for c in app.caption if c.value.startswith("MLB standings"))
    assert line.endswith("Data through Sep 28, 2025.")  # the last loaded game, not today
    assert app.session_state["main_tab"] == "Explore"
    assert not app.exception


def test_advanced_over_dates_offers_the_same_stats_as_a_season(db_path):
    app = page("Leaders")
    app.selectbox(key="period_kind").set_value("Season as of").run()
    app.selectbox(key="leaders_category").set_value("Advanced").run()
    assert app.selectbox(key="leaders_top").value == 10
    stats = app.selectbox(key="leaders_stat_Batting_Advanced")
    assert (stats.value, stats.options[:3], stats.options[-1]) == (
        "war", ["Total WAR", "Batting WAR", "wRC+"], "WPA"
    )  # fmt: skip
    assert not app.exception


def test_the_team_page_draws_advanced_over_dates(db_path):
    app = page("Teams")
    app.selectbox(key="period_kind").set_value("Season as of").run()
    app.selectbox(key="team").select("AAA").run()
    app.selectbox(key="team_category").set_value("Advanced").run()
    assert not app.exception


def test_an_empty_players_view_says_where_to_start(db_path):
    app = page("Players")
    assert any("open one from Leaders or Teams" in info.value for info in app.info)
    assert not app.exception


def test_the_top_five_players_follow_the_dates(db_path, monkeypatch):
    # Regression: with August chosen, the buttons were the whole season's leaders.
    asked = []

    def leaders(con, side, category, period, stat, **kwargs):
        asked.append((side, category, stat, period))
        return [{"player_id": "batta001", "player_name": "Ann Batter", "teams": "Alphas"}]

    monkeypatch.setattr(views, "leaders", leaders)
    with connect(db_path) as con:  # a line in April, so the card has something to show
        game_batting(con, "AAA202504010", date(2025, 4, 1), "AAA")
    app = page("Players")
    start_with = "Or start with the top five in WAR (batting plus pitching), "
    assert any(c.value == f"{start_with}2025 season:" for c in app.caption)
    app.selectbox(key="quick_period").select("April").run()
    assert any(c.value == f"{start_with}Apr 1 to Apr 30, 2025:" for c in app.caption)
    april = Period(2025, date(2025, 4, 1), date(2025, 4, 30))
    assert asked[-1] == ("Batting", "Advanced", "war", april)
    app.button(key="top_player|batta001").click().run()
    assert app.session_state["player"] == "batta001"
    assert period_bar(app).startswith("Apr 1 to Apr 30, 2025")


# ---- The season chart ----------------------------------------------------------------------


def day_rows(day, **records):
    """standings_by_date rows for one AL East date, from team="W-L", best first."""
    pairs = {team: tuple(map(int, record.split("-"))) for team, record in records.items()}
    best = max(wins - losses for wins, losses in pairs.values())
    return [
        {"standings_date": day, "team_id": team, "team_code": team, "league": "AL",
         "division": "East", "wins": wins, "losses": losses, "games_above_500": wins - losses,
         "games_behind": (best - (wins - losses)) / 2}
        for team, (wins, losses) in pairs.items()
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("records", "sentence"),
    [
        ({"NYY": "94-68", "TOR": "94-68", "BOS": "89-73", "TBR": "77-85"},
         "Through Sep 28: NYY and TOR tied at 94-68, BOS 5 back."),
        ({"CLE": "88-74", "DET": "87-75", "MIN": "70-92"},
         "Through Sep 28: CLE leads at 88-74, DET 1 back."),
        ({"AAA": "50-30", "BBB": "47-32", "CCC": "47-32"},
         "Through Sep 28: AAA leads at 50-30, BBB and CCC 2.5 back."),
        ({"AAA": "48-37", "BBB": "47-36", "CCC": "40-40"},
         "Through Sep 28: AAA (48-37) and BBB (47-36) tied for the lead, CCC 5.5 back."),
        ({"AAA": "9-9", "BBB": "9-9", "CCC": "9-9"},
         "Through Sep 28: AAA, BBB and CCC tied at 9-9."),
    ],
)  # fmt: skip
def test_the_race_sentence_names_the_leader_or_the_tie_and_who_is_next(records, sentence):
    earlier = day_rows(date(2025, 9, 27), **dict.fromkeys(records, "1-0"))
    assert views.race_sentence(earlier + day_rows(LAST, **records)) == sentence


def test_teams_with_the_same_record_share_a_label():
    rows = day_rows(LAST, TOR="94-68", NYY="94-68", BOS="89-73")
    assert views.line_labels(rows) == [
        ("NYY, TOR 94-68 (tied)", 26, ["NYY", "TOR"]),
        ("BOS 89-73", 16, ["BOS"]),
    ]


def test_labels_are_moved_apart_only_when_they_would_overlap():
    assert views.spread([26, 16, -10], 3) == [26, 16, -10]
    assert views.spread([10, 11], 3) == [9, 12]
    assert views.spread([11, 10, 10.5, -5], 2) == [12.5, 8.5, 10.5, -5]


def layers(rows):
    """The season chart's layers: zero line, team lines, connectors, labels and day lists."""
    return views.season_chart(rows)["layer"]


def test_the_season_chart_has_a_line_per_team_and_a_scale_that_includes_zero():
    rows = day_rows(date(2025, 9, 27), AAA="60-20", BBB="50-31")
    rows += day_rows(LAST, AAA="61-20", BBB="50-32")
    _, lines, _, labels, _ = layers(rows)
    assert lines["data"]["values"][-1] == {
        "day": "2025-09-28T00:00:00", "team": "BBB", "margin": 18
    }  # fmt: skip
    low, high = lines["encoding"]["y"]["scale"]["domain"]
    assert low < 0 and high > 41
    assert [row["label"] for row in labels["data"]["values"]] == ["AAA 61-20", "BBB 50-32"]


def test_lines_differ_without_color_and_a_shared_label_gets_a_key():
    styles = [tuple(map(str, style[1:])) for style in views.LINE_STYLES]
    assert len(set(styles)) == 5
    assert sum(dash != [1, 0] for _, dash, _ in views.LINE_STYLES) == 2
    five = {"AAA": "5-1", "BBB": "4-1", "CCC": "3-3", "DDD": "2-4", "EEE": "1-5"}
    encoding = layers(day_rows(LAST, **five))[1]["encoding"]
    # Regression: without "ordinal", Vega-Lite spread the widths evenly and they looked the same.
    assert encoding["strokeWidth"]["scale"]["type"] == "ordinal"
    assert encoding["color"]["legend"] is None
    tied = layers(day_rows(LAST, **five | {"BBB": "5-1"}))[1]["encoding"]
    assert tied["color"]["legend"]["orient"] == "top"


def test_pointing_at_a_date_lists_the_teams_in_order():
    rows = day_rows(date(2025, 6, 23), NYY="45-33", TBR="43-35", BOS="40-40", BAL="34-44")
    assert views.day_lists(rows) == [
        {"day": "2025-06-23T00:00:00", "date": "Jun 23",
         "team_1": "NYY 45-33, +12, GB -", "team_2": "TBR 43-35, +8, GB 2",
         "team_3": "BOS 40-40, .500, GB 6", "team_4": "BAL 34-44, -10, GB 11"}
    ]  # fmt: skip


@pytest.fixture
def charts(monkeypatch):
    """Each season chart drawn, as (key, alt text)."""
    drawn = []

    def vega_lite_chart(**kwargs):
        drawn.append((kwargs["key"], kwargs["alt"]))

    monkeypatch.setattr(st, "vega_lite_chart", vega_lite_chart)
    return drawn


def play_ten_games(db_path):
    with connect(db_path) as con:
        for day in range(1, 11):
            add_game(con, f"AAA202506{day:02}0", date(2025, 6, day), "AAA", "BBB", home_won=True)


def test_each_division_has_its_season_chart_beside_its_table(db_path, charts):
    play_ten_games(db_path)
    app = page()
    sentence = "Through Sep 28: AAA leads at 11-1, BBB 10 back."
    assert charts[0] == ("season_chart|AL East", f"AL East season chart. {sentence}")
    shown = [caption.value for caption in app.caption]
    assert sentence in shown and views.CHART_NOTE in shown
    columns = list(app.columns)
    at = next(i for i, c in enumerate(columns) if "**AL East**" in [m.value for m in c.markdown])
    left, right = columns[at : at + 2]
    assert left.dataframe
    assert right.caption[0].value == sentence and not right.dataframe
    assert not app.exception


def test_a_line_separates_divisions_and_a_heading_starts_each_league(db_path, charts):
    with connect(db_path) as con:
        for team, league, division in (("CCC", "AL", "West"), ("DDD", "NL", "East")):
            add_team(con, 2025, team, team, league=league, division=division)
        for day in range(1, 11):
            when = date(2025, 6, day)
            add_game(con, f"AAA202506{day:02}0", when, "AAA", "BBB", home_won=True)
            add_game(con, f"CCC202506{day:02}0", when, "CCC", "DDD", home_won=True)
    app = page()
    headings = ("#### American League", "#### National League", "**AL East**", "**AL West**")
    headings += ("**NL East**",)
    assert [m.value for m in app.tabs[2].markdown if m.value in headings] == [
        "#### American League", "**AL East**", "**AL West**", "#### National League", "**NL East**"
    ]  # fmt: skip
    assert len(app.tabs[2].divider) == 2  # three divisions
    app.selectbox(key="quick_period").select("June").run()  # tables only, two across
    assert not app.tabs[2].divider and not app.exception


def test_the_season_chart_ends_on_the_date_viewed(db_path, charts):
    play_ten_games(db_path)
    app = page()
    charts.clear()
    app.selectbox(key="period_kind").set_value("Season as of").run()
    app.date_input(key="as_of_box").set_value(date(2025, 6, 9)).run()
    east = [alt for key, alt in charts if key == "season_chart|AL East"]
    assert "Through Jun 9: AAA leads at 10-0, BBB 10 back." in east[-1]


def test_the_season_chart_says_why_it_is_not_there(db_path, charts):
    early = "The chart starts once every team has played 10 games."
    ranges = (
        "The season chart runs from opening day. Choose Whole season or Season as of to see it."
    )
    app = page()  # two games each
    assert early in [caption.value for caption in app.caption]
    app.selectbox(key="quick_period").select("April").run()
    shown = [caption.value for caption in app.caption]
    assert ranges in shown and early not in shown and views.CHART_NOTE not in shown
    assert any("|AL East|" in frame.key for frame in app.dataframe)  # the tables stay
    pick_dates(app, date(2025, 5, 1), date(2025, 5, 2))
    assert [info.value for info in app.info] == [
        "No games were played from May 1 to May 2, 2025. Pick other dates."
    ]
    assert not charts and not app.exception


def test_a_team_that_has_not_played_keeps_the_chart_back():
    rows = day_rows(LAST, AAA="10-2", BBB="2-10")
    assert views.no_season_chart(Period(2025), rows) is None
    rows += day_rows(LAST, CCC="0-0")
    assert "every team has played 10 games" in views.no_season_chart(Period(2025), rows)


# ---- The wild-card chart -------------------------------------------------------------------


def race_day(day, spot, leaders=(), holders=(), outside=(), league="AL", tie=False):
    """One league's standings_by_date rows for one date. Holders are (team, "W-L", rank, games
    ahead) and outside teams are (team, "W-L", rank, games behind); `spot` is the last holder's
    wins minus losses."""

    def row(team, record, rank=None, behind=None, leads=False, holds=False):
        wins, losses = map(int, record.split("-"))
        return {
            "standings_date": day, "team_id": team, "team_code": team, "league": league,
            "wins": wins, "losses": losses, "games_above_500": wins - losses,
            "is_division_leader": leads, "holds_wild_card": holds, "wild_card_rank": rank,
            "wild_card_games_behind": behind, "last_spot_above_500": spot,
            "wild_card_tie": tie and holds and rank == max(h[2] for h in holders),
        }  # fmt: skip

    return [
        *(row(team, record, leads=True) for team, record in leaders),
        *(row(t, record, rank, -ahead, holds=True) for t, record, rank, ahead in holders),
        *(row(t, record, rank, behind) for t, record, rank, behind in outside),
    ]


JULY = race_day(
    date(2025, 7, 1), 3,
    leaders=[("NYY", "48-37"), ("DET", "53-32")],
    holders=[("TOR", "47-38", 1, 4.5), ("TBR", "47-39", 2, 4), ("SEA", "44-41", 3, 1.5)],
    outside=[("LAA", "42-42", 4, 1.5), ("BOS", "43-44", 5, 2), ("TEX", "42-44", 6, 2.5),
             ("CLE", "42-44", 6, 2.5), ("MIN", "40-45", 8, 4), ("CHW", "28-57", 9, 16)],
)  # fmt: skip


def codes(rows):
    return [row["team_code"] for row in rows]


def test_the_race_highlights_the_holders_and_the_three_closest_with_ties():
    holders, chasers = views.race_teams(JULY)
    assert codes(holders) == ["TOR", "TBR", "SEA"]
    assert codes(chasers) == ["LAA", "BOS", "CLE", "TEX"]  # tied for third closest
    far = race_day(LAST, 12, holders=[("HOU", "87-75", 1, 5)],
                   outside=[("KCR", "82-80", 2, 5), ("TEX", "81-81", 3, 6)])  # fmt: skip
    assert codes(views.race_teams(far)[1]) == ["KCR"]  # within 5 games


def test_the_wild_card_sentence_names_the_last_spot():
    assert views.wild_card_sentence(JULY) == (
        "Through Jul 1: SEA holds the last AL spot, 1.5 games ahead of LAA."
    )
    assert views.leaders_not_shown(JULY) == "Division leaders not shown: DET and NYY."


@pytest.mark.parametrize(
    ("day", "text"),
    [
        (race_day(LAST, 4, holders=[("CHC", "92-70", 1, 11), ("CIN", "83-79", 2, 1),
                                    ("NYM", "83-79", 2, 1)],
                  outside=[("SFG", "82-80", 4, 1)], league="NL", tie=True),
         "CIN and NYM tied for the last NL spot, 1 game ahead of SFG."),
        (race_day(LAST, 3, holders=[("KCR", "7-4", 1, 0.5), ("NYY", "7-4", 1, 0.5)],
                  outside=[("BOS", "6-4", 3, 0.5)]),
         "KCR and NYY hold the last 2 AL spots, 0.5 games ahead of BOS."),
        (race_day(LAST, 1, holders=[("AAA", "5-4", 1, 0)], outside=[("BBB", "6-5", 2, 0)]),
         "AAA holds the last AL spot, ahead of BBB on winning percentage."),
        (race_day(LAST, None, leaders=[("AAA", "3-1"), ("BBB", "3-1")],
                  outside=[("CCC", "1-3", 1, None)]),
         "teams tied for division leads hold every AL wild-card spot."),
    ],
)  # fmt: skip
def test_the_wild_card_sentence_for_ties_and_no_spots(day, text):
    assert views.wild_card_sentence(day) == f"Through Sep 28: {text}"


def test_the_wild_card_chart_leaves_out_leaders_and_greys_the_rest():
    zero, others, lines, _, labels, pointer = views.wild_card_chart(JULY)["layer"]
    styled = {point["team"] for point in lines["data"]["values"]}
    assert styled == {"Last spot", "TOR", "TBR", "SEA", "LAA", "BOS", "CLE", "TEX"}
    assert {point["team"] for point in others["data"]["values"]} == {"MIN", "CHW"}
    scale = lines["encoding"]["strokeDash"]["scale"]
    dashes = dict(zip(scale["domain"], scale["range"], strict=True))
    assert [dashes[team] == [1, 0] for team in ("TOR", "TBR", "SEA")] == [True] * 3
    assert not any(dashes[team] == [1, 0] for team in ("Last spot", "LAA", "BOS", "CLE", "TEX"))
    shown = [row["label"] for row in labels["data"]["values"]]
    assert "Last spot" in shown and "CLE, TEX 42-44 (tied)" in shown
    # Regression: a team 29 under .500 stretched the scale and flattened the race.
    low, _ = lines["encoding"]["y"]["scale"]["domain"]
    assert -29 < low < -2 and others["mark"]["clip"]
    assert not any("CHW" in point["heading"] for point in pointer["data"]["values"])


def test_the_last_spot_line_has_a_gap_when_tied_leaders_hold_every_spot():
    days = [date(2025, 4, day) for day in (1, 2, 3)]
    rows = [
        row
        for day, spot in zip(days, (2, None, 1), strict=True)
        for row in race_day(
            day, spot, leaders=[("AAA", "4-0")],
            holders=[("BBB", "3-1", 1, 1)] if spot else [],
            outside=[("CCC", "1-3", 2, 1 if spot else None)],
        )
    ]  # fmt: skip
    chart = views.wild_card_chart(rows)["layer"]
    spots = [p for p in chart[2]["data"]["values"] if p["team"] == "Last spot"]
    assert [(p["day"][:10], p["margin"], p["run"]) for p in spots] == [
        ("2025-04-01", 2, 0), ("2025-04-03", 1, 1)
    ]  # fmt: skip
    assert chart[2]["encoding"]["detail"] == {"field": "run"}
    told = {(p["heading"], p["last_spot"]) for p in chart[-1]["data"]["values"]}
    assert ("BBB, Apr 1", "BBB 3-1") in told
    assert ("CCC, Apr 2", "Taken by tied division leaders") in told


def test_neutral_colors_follow_the_theme_in_the_browser():
    # Regression: a color picked in Python stayed white after a switch to the light theme.
    race = views.wild_card_chart(JULY)["layer"]
    division = layers(day_rows(LAST, AAA="60-20", BBB="50-31"))
    assert race[4]["mark"]["type"] == division[3]["mark"]["type"] == "text"
    drawn = [race[4]["mark"]["color"], division[3]["mark"]["color"]]
    drawn += [race[2]["encoding"]["color"]["scale"]["range"][0], race[0]["mark"]["color"]]
    assert all("luminance(background)" in color["expr"] for color in drawn)


def test_pointing_at_a_line_tells_the_record_and_who_held_the_last_spot():
    points = views.wild_card_chart(JULY)["layer"][-1]["data"]["values"]
    seattle = next(point for point in points if point["heading"] == "SEA, Jul 1")
    assert {k: seattle[k] for k in ("record", "above", "behind", "last_spot")} == {
        "record": "44-41", "above": "+3", "behind": "+1.5", "last_spot": "SEA 44-41"
    }  # fmt: skip


def league_tab(app, name):
    return next(tab for tab in app.tabs if tab.label == name)


def add_national_league(db_path):
    """Two NL East teams that play ten games, as the AL East's do in play_ten_games."""
    with connect(db_path) as con:
        for team in ("CCC", "DDD"):
            add_team(con, 2025, team, team, league="NL")
        for day in range(1, 11):
            add_game(con, f"CCC202506{day:02}0", date(2025, 6, day), "CCC", "DDD", home_won=True)


def test_each_league_has_its_wild_card_chart_under_its_tables(db_path, charts):
    app = page()  # two games each, so no charts yet
    early = "The chart starts once every team has played 10 games."
    assert early in [c.value for c in league_tab(app, "American League").caption]
    play_ten_games(db_path)
    app = page()
    assert [key for key, _ in charts] == ["season_chart|AL East", "season_chart|AL wild-card"]
    shown = [caption.value for caption in app.caption]
    assert "Division leaders not shown: AAA." in shown and views.RACE_NOTE in shown
    assert any("|AL|Division leaders|" in frame.key for frame in app.dataframe)
    tab = league_tab(app, "American League")
    assert not tab.columns  # nothing beside anything: the chart has the full width
    in_order = [c.value for c in tab.caption]
    assert in_order.index("Chasing a wild card") < in_order.index(
        "Division leaders not shown: AAA."
    )
    assert not app.exception


@pytest.mark.parametrize("quick_period", [None, "June"])
def test_each_league_tab_has_only_that_leagues_tables_and_chart(db_path, charts, quick_period):
    play_ten_games(db_path)
    add_national_league(db_path)
    app = page()
    if quick_period:  # a date range has the same two tabs, without charts
        app.selectbox(key="quick_period").select(quick_period).run()
    for name, code, other in (("American League", "AL", "NL"), ("National League", "NL", "AL")):
        tab = league_tab(app, name)
        keys = [frame.key for frame in tab.dataframe]
        assert keys and all(key.startswith(f"standings|{code}|") for key in keys)
        shown = " ".join(caption.value for caption in tab.caption)
        leaders = {"AL": "AAA", "NL": "CCC"}
        assert (f"not shown: {leaders[code]}." in shown) == (quick_period is None)
        assert f"not shown: {leaders[other]}." not in shown
    assert not app.exception


def test_a_league_with_no_games_keeps_its_tab(db_path):
    app = page()  # the small database has only AL teams
    message = "No National League games in these dates."
    assert [c.value for c in league_tab(app, "National League").caption] == [message]
    assert not app.exception


# ---- The Ask tab ----------------------------------------------------------------------------


@pytest.fixture
def fake_agent(monkeypatch):
    """Replace the agent with one that answers from a script, so no API call is made."""
    from saber.agent import loop

    asked = []
    interrupted = ["stop"]  # stopped the first time only, so it can be asked again

    def fake_init(self, db_path, **kwargs):
        self.db_path = db_path

    def fake_ask(self, question, history, *, before_request=None):
        asked.append(question)
        if question == "fail":
            raise RuntimeError("network down")
        if question in interrupted:  # as after Stop: Streamlit ends the script, saying nothing
            interrupted.remove(question)
            history.append({"role": "user", "content": question})
            raise StopException
        history += [{"role": "user", "content": question}, {"role": "assistant", "content": []}]
        step = loop.Step(
            "run_sql",
            {"query": "select 1"},
            ok=True,
            summary="1 row(s)",
            sql="select count(*) from analytics.fct_games",
        )
        usage = loop.Usage(input_tokens=10, output_tokens=5, cache_read_tokens=100, requests=2)
        return loop.Answer(text=f"Answer to: {question}", steps=[step], usage=usage)

    monkeypatch.setattr(loop.Agent, "__init__", fake_init)
    monkeypatch.setattr(loop.Agent, "ask", fake_ask)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    return asked


def test_the_ask_tab_answers_and_shows_how(db_path, fake_agent):
    app = page("Ask")
    assert not app.exception
    assert not app.warning
    app.chat_input[0].set_value("How many games?").run()
    assert fake_agent == ["How many games?"]
    assert any(text.value == "Answer to: How many games?" for text in app.markdown)
    assert [code.value for code in app.code] == ["select count(*) from analytics.fct_games"]
    assert any(text.value == "1. Searched the stats tables: 1 row(s)" for text in app.markdown)
    assert not any("from cache" in caption.value for caption in app.caption)
    app.toggle(key="ask_details_0").set_value(True).run()  # tools and tokens: on request
    assert any("Tool `run_sql`" in caption.value for caption in app.caption)
    assert '{"query": "select 1"}' not in [code.value for code in app.code]  # SQL shown once
    assert any("from cache" in caption.value for caption in app.caption)


def test_the_ask_tab_keeps_the_conversation_and_can_start_over(db_path, fake_agent):
    app = page("Ask")
    app.chat_input[0].set_value("First?").run()
    app.chat_input[0].set_value("Second?").run()
    replies = [text.value for text in app.markdown if text.value.startswith("Answer to:")]
    assert replies == ["Answer to: First?", "Answer to: Second?"]
    assert len(app.session_state["ask_history"]) == 4
    app.button(key="ask_new_chat").click().run()
    assert not [text.value for text in app.markdown if text.value.startswith("Answer to:")]
    assert app.session_state["ask_history"] == []


@pytest.mark.parametrize(
    ("seasons", "phrase"),
    [
        ([2025], "the 2025 season"),
        ([2026, 2025], "the 2025 and 2026 seasons"),
        (list(range(2026, 2014, -1)), "the 2015 to 2026 seasons"),
        ([2025, 2017, 2015], "the 2015, 2017 and 2025 seasons"),  # doesn't claim 2016
    ],
)
def test_the_ask_intro_names_the_loaded_seasons(seasons, phrase):
    assert views.ask_intro(seasons).startswith(f"Ask about {phrase} in plain words.")


def test_an_empty_chat_has_a_header_and_an_example_and_says_what_it_cant_do(db_path, fake_agent):
    app = page("Ask")
    assert views.ask_intro([2025]) in [c.value for c in app.caption]  # from the loaded data
    assert "##### Ask Saber" in shown(app)
    assert [b.key for b in app.button] == ["ask_new_chat"]  # no sample questions to click
    example = "Whose slider gets the most swings and misses?"
    assert app.chat_input[0].placeholder == f"Try: {example}"
    app.chat_input[0].set_value("First?").run()
    assert "##### Ask Saber" in shown(app)  # the header stays above an open chat
    assert any("remember this conversation" in c.value for c in app.caption)
    assert not app.exception


@pytest.mark.parametrize("asked", ["first", "follow-up"])
def test_a_new_question_waits_above_the_question_box(db_path, fake_agent, monkeypatch, asked):
    # Regression: the question and its spinner were drawn under the box, then jumped above it.
    app = page("Ask")
    if asked == "follow-up":
        app.chat_input[0].set_value("Before?").run()
    # Without the rerun that follows an answer, the page stays as it looks while waiting.
    monkeypatch.setattr(st, "rerun", lambda *args, **kwargs: None)
    app.chat_input[0].set_value("Waiting?").run()
    question = fake_agent[-1]
    assert f"Answer to: {question}" not in replies(app)  # still waiting
    drawn = list(app.main)
    shown = next(n for n, e in enumerate(drawn) if e.type == "markdown" and e.value == question)
    box = next(n for n, e in enumerate(drawn) if e.type == "chat_input")
    assert shown < box
    assert not app.exception


def test_an_api_failure_shows_an_error_and_keeps_the_chat(db_path, fake_agent):
    app = page("Ask")
    app.chat_input[0].set_value("fail").run()
    assert any("network down" in error.value for error in app.error)
    assert not app.exception


STOPPED = "Stopped before an answer. Nothing was saved."


def shown(app):
    """Every piece of text on the page, questions included."""
    return [text.value for text in app.markdown]


def stop_messages(app):
    return [info.value for info in app.info if info.value == STOPPED]


def stopped_page(before=None):
    """The Ask page after a question was stopped, on the next click, which shows the message."""
    app = page("Ask")
    if before:
        app.chat_input[0].set_value(before).run()
    app.chat_input[0].set_value("stop").run()
    assert not stop_messages(app)  # Streamlit can't draw anything more in a stopped run
    return app.run()


def test_a_stopped_question_says_so_and_is_not_saved(db_path, fake_agent):
    # Regression: the question vanished on the next click, with no message.
    app = stopped_page()
    assert stop_messages(app) == [STOPPED]
    assert "stop" in shown(app)
    assert saved_chats(db_path) == []
    assert app.session_state["ask_turns"] == app.session_state["ask_history"] == []
    app.run()
    assert stop_messages(app) == [STOPPED]  # it stays until it is dealt with
    assert fake_agent == ["stop"]  # and nothing is asked again without a click
    assert not app.exception


def test_ask_again_sends_a_stopped_question_once(db_path, fake_agent):
    app = stopped_page(before="First?")
    app.button(key="ask_stopped_again").click().run()
    assert fake_agent == ["First?", "stop", "stop"]
    assert "Answer to: stop" in replies(app)
    assert not stop_messages(app)
    app.run()
    assert len(fake_agent) == 3
    assert [turn["question"] for turn in app.session_state["ask_turns"]] == ["First?", "stop"]
    assert not app.exception


@pytest.mark.parametrize("clear_by", ["ask_stopped_dismiss", "ask_new_chat", "ask_open_", "ask"])
def test_a_stopped_question_goes_away(db_path, fake_agent, clear_by):
    app = stopped_page(before="First?")
    if clear_by == "ask":
        app.chat_input[0].set_value("Second?").run()
    else:
        chat_id = saved_chats(db_path)[0]["id"]
        key = f"{clear_by}{chat_id}" if clear_by == "ask_open_" else clear_by
        app.button(key=key).click().run()
    assert not stop_messages(app)
    assert "stop" not in shown(app)
    assert ("First?" in shown(app)) == (clear_by != "ask_new_chat")
    assert fake_agent.count("stop") == 1
    assert not app.exception


def test_a_stopped_question_is_still_there_after_a_visit_to_explore(db_path, fake_agent):
    app = stopped_page()
    open_tab(app, "Standings")
    open_tab(app, "Ask")
    assert stop_messages(app) == [STOPPED]


def test_a_stopped_question_never_reaches_the_history(db_path, fake_agent, monkeypatch):
    # Regression: after Stop the agent kept running, and wrote to the history that the next
    # question was using. The saved chat then held a question that nobody could see.
    from saber.agent import loop
    from saber.app import history

    given = []
    ask = loop.Agent.ask

    def keep_history(self, question, history, **kwargs):
        given.append(history)
        return ask(self, question, history, **kwargs)

    monkeypatch.setattr(loop.Agent, "ask", keep_history)
    app = stopped_page(before="First?")
    given[-1].append({"role": "assistant", "content": "too late"})  # it is still running
    app.chat_input[0].set_value("Second?").run()
    saved = history.load_chat(saved_chats(db_path)[0]["id"])
    asked = [turn["content"] for turn in saved["history"] if turn["role"] == "user"]
    assert asked == ["First?", "Second?"]
    assert len(saved["history"]) == len(app.session_state["ask_history"]) == 4


def test_the_agent_is_told_to_stop_between_requests(db_path, fake_agent, monkeypatch):
    # The agent makes no Streamlit calls, so without this check Stop waits for its answer.
    from saber.agent import loop

    checks = []

    def ask(self, question, history, *, before_request=None):
        checks.append(before_request)
        before_request()  # does nothing while nobody has pressed Stop
        return loop.Answer(text="ok")

    monkeypatch.setattr(loop.Agent, "ask", ask)
    app = page("Ask")
    app.chat_input[0].set_value("First?").run()
    assert checks and "ok" in shown(app)
    assert not app.exception


def test_an_api_failure_does_not_say_stopped(db_path, fake_agent):
    app = page("Ask")
    app.chat_input[0].set_value("fail").run()
    app.run()
    assert any("network down" in error.value for error in app.error)
    assert not stop_messages(app)


def test_the_ask_tab_says_when_no_api_key_is_set(db_path, monkeypatch):
    # Regression: get_settings() calls load_dotenv(), which put a developer's real key from
    # .env back into the environment, so the warning never showed once .env had a key.
    from saber import config

    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    app = page("Ask")
    assert any("ANTHROPIC_API_KEY" in warning.value for warning in app.warning)
    assert not app.exception


# ---- Saved chats ----------------------------------------------------------------------------


def saved_chats(db_path):
    """The chats saved under the test's data folder (set by the db_path fixture)."""
    from saber.app import history

    return history.list_chats(db_path.parent / "data" / "chats")


def replies(app: AppTest) -> list[str]:
    return [text.value for text in app.markdown if text.value.startswith("Answer to:")]


def test_each_answer_saves_the_chat_titled_from_its_first_question(db_path, fake_agent):
    app = page("Ask")
    assert "Your chats are saved here after each answer." in [c.value for c in app.caption]
    app.chat_input[0].set_value("First?").run()
    app.chat_input[0].set_value("Second?").run()
    chats = saved_chats(db_path)
    assert [chat["title"] for chat in chats] == ["First?"]  # one chat, saved twice
    assert app.button(key=f"ask_open_{chats[0]['id']}").label == "First?"
    assert any(caption.value == "Today" for caption in app.caption)


def test_a_reopened_chat_shows_its_turns_and_takes_follow_ups(db_path, fake_agent):
    app = page("Ask")
    app.chat_input[0].set_value("First?").run()
    chat_id = saved_chats(db_path)[0]["id"]

    app = page("Ask")  # a reload: a new browser session
    assert replies(app) == []
    app.button(key=f"ask_open_{chat_id}").click().run()
    assert replies(app) == ["Answer to: First?"]
    assert [code.value for code in app.code] == ["select count(*) from analytics.fct_games"]
    assert len(app.session_state["ask_history"]) == 2
    app.chat_input[0].set_value("Follow-up?").run()
    assert replies(app) == ["Answer to: First?", "Answer to: Follow-up?"]
    assert len(app.session_state["ask_history"]) == 4  # the follow-up saw the old history
    assert [chat["id"] for chat in saved_chats(db_path)] == [chat_id]  # same chat, not a new one
    assert not app.exception


def test_new_chat_starts_another_file_and_lists_it_first(db_path, fake_agent):
    app = page("Ask")
    app.chat_input[0].set_value("Older?").run()
    app.button(key="ask_new_chat").click().run()
    assert replies(app) == []
    app.chat_input[0].set_value("Newer?").run()
    assert [chat["title"] for chat in saved_chats(db_path)] == ["Newer?", "Older?"]


def test_delete_asks_first_and_moves_the_file_aside(db_path, fake_agent):
    app = page("Ask")
    app.chat_input[0].set_value("Delete me?").run()
    chat_id = saved_chats(db_path)[0]["id"]
    app.button(key=f"ask_delete_{chat_id}").click().run()
    app.button(key=f"ask_delete_no_{chat_id}").click().run()  # Cancel keeps it
    assert len(saved_chats(db_path)) == 1
    app.button(key=f"ask_delete_{chat_id}").click().run()
    app.button(key=f"ask_delete_yes_{chat_id}").click().run()
    assert saved_chats(db_path) == []
    assert (db_path.parent / "data" / "chats" / "deleted" / f"{chat_id}.json").exists()
    assert replies(app) == []  # it was open, so the Ask tab empties
    assert not app.exception


def test_a_failed_question_is_not_saved(db_path, fake_agent):
    app = page("Ask")
    app.chat_input[0].set_value("fail").run()
    assert saved_chats(db_path) == []
    app.chat_input[0].set_value("Works?").run()
    chats = saved_chats(db_path)
    assert [chat["title"] for chat in chats] == ["Works?"]


def saved_feedback(db_path) -> list[dict | None]:
    """The rating saved with each answer of the only saved chat."""
    from saber.app import history

    folder = db_path.parent / "data" / "chats"
    [chat] = saved_chats(db_path)
    return [turn["feedback"] for turn in history.load_chat(chat["id"], folder)["turns"]]


def rate(app: AppTest, db_path, number: int, thumb: int | None) -> AppTest:
    """Click a thumb (0 down, 1 up) under one answer, or clear it with None."""
    chat_id = saved_chats(db_path)[0]["id"]
    return app.feedback(key=f"ask_rating_{chat_id}_{number}").set_value(thumb).run()


def rating_lines(app: AppTest) -> list[str]:
    """What the page says about ratings, leaving out the question beside the thumbs."""
    return [c.value for c in app.caption if c.value.startswith(("Rated ", "Rating "))]


def rated_down(db_path, reason: str) -> AppTest:
    """A chat with one answer, rated not helpful for this reason, without pressing the button."""
    app = page("Ask")
    app.chat_input[0].set_value("First?").run()
    rate(app, db_path, 0, 0)
    app.text_area[0].set_value(reason).run()
    return app


def test_a_thumbs_down_is_saved_at_once_and_then_takes_a_reason(db_path, fake_agent):
    app = page("Ask")
    app.chat_input[0].set_value("fail").run()  # a failed question can't be rated or saved
    assert not app.feedback
    app.chat_input[0].set_value("First?").run()
    app.chat_input[0].set_value("Second?").run()
    assert [c.value for c in app.caption].count("Was this answer helpful?") == 2
    before = saved_chats(db_path)
    assert not app.text_area and not rating_lines(app)
    rate(app, db_path, 1, 0)
    first, second = saved_feedback(db_path)
    assert first is None and second["rating"] == "down" and "reason" not in second
    assert rating_lines(app) == ["Rated not helpful. Saved with this chat."]
    app.text_area[0].set_value("Wrong team").run()  # leaving the box is enough
    assert saved_feedback(db_path)[1]["reason"] == "Wrong team"
    assert rating_lines(app) == ["Rated not helpful, with your reason. Saved with this chat."]
    assert saved_chats(db_path) == before  # rating doesn't change the chat's place in the list
    app.chat_input[0].set_value("Third?").run()  # the next answer saves the chat again
    assert saved_feedback(db_path)[1]["reason"] == "Wrong team"
    app.text_area[0].set_value("")
    next(b for b in app.button if b.label == "Save reason").click().run()
    assert "reason" not in saved_feedback(db_path)[1]  # an emptied box removes it
    assert rating_lines(app) == ["Rated not helpful. Saved with this chat."]
    assert not app.exception


def test_a_reason_survives_a_visit_to_explore(db_path, fake_agent):
    # Regression: the box was in a form, so text was lost unless "Save reason" was pressed.
    app = rated_down(db_path, "Wrong team")
    app.session_state["main_tab"] = "Explore"
    app.run()
    assert not app.text_area
    app.session_state["main_tab"] = "Ask"
    app.run()
    assert app.feedback[0].value == 0 and app.text_area[0].value == "Wrong team"
    assert not app.exception


def test_a_reason_survives_clearing_the_rating_and_choosing_it_again(db_path, fake_agent):
    app = rated_down(db_path, "Wrong team")
    rate(app, db_path, 0, None)
    assert saved_feedback(db_path) == [{"rating": None, "reason": "Wrong team"}]
    assert rating_lines(app) == ["Rating removed."] and not app.text_area
    app.run()
    assert rating_lines(app) == []  # said once; then it looks like any unrated answer
    rate(app, db_path, 0, 1)  # a slip onto the other thumb doesn't lose it either
    assert rating_lines(app) == ["Rated helpful. Saved with this chat."] and not app.text_area
    rate(app, db_path, 0, 0)
    assert app.text_area[0].value == "Wrong team"
    assert saved_feedback(db_path)[0]["reason"] == "Wrong team"
    assert not app.exception


def test_a_rating_without_a_reason_clears_to_nothing(db_path, fake_agent):
    app = page("Ask")
    app.chat_input[0].set_value("First?").run()
    rate(app, db_path, 0, 1)
    rate(app, db_path, 0, None)
    assert saved_feedback(db_path) == [None]
    assert not app.exception


def test_a_reopened_chat_shows_its_rating_and_a_new_chat_starts_unrated(db_path, fake_agent):
    rated_down(db_path, "Wrong team")
    chat_id = saved_chats(db_path)[0]["id"]

    app = page("Ask")  # a reload: a new browser session
    app.button(key=f"ask_open_{chat_id}").click().run()
    assert app.feedback[0].value == 0 and app.text_area[0].value == "Wrong team"
    app.button(key="ask_new_chat").click().run()
    app.chat_input[0].set_value("Other?").run()
    assert app.feedback[0].value is None and not app.text_area
    assert not app.exception


@pytest.mark.parametrize("leave_by", ["ask_new_chat", "ask_open_"])
def test_a_reason_goes_to_its_own_chat_when_one_click_also_leaves_it(db_path, fake_agent, leave_by):
    # Leaving the box and the click that left it can arrive together, in either order.
    app = page("Ask")
    app.chat_input[0].set_value("Other?").run()
    other = saved_chats(db_path)[0]["id"]
    app.button(key="ask_new_chat").click().run()
    app.chat_input[0].set_value("fail").run()  # not in the file, so it must not shift the count
    app.chat_input[0].set_value("Rated?").run()
    rated = saved_chats(db_path)[0]["id"]
    rate(app, db_path, 0, 0)
    app.text_area[0].set_value("Wrong team")
    key = leave_by if leave_by == "ask_new_chat" else f"{leave_by}{other}"
    app.button(key=key).click().run()

    from saber.app import history

    folder = db_path.parent / "data" / "chats"
    [saved] = history.load_chat(rated, folder)["turns"]
    assert saved["feedback"]["rating"] == "down" and saved["feedback"]["reason"] == "Wrong team"
    assert history.load_chat(other, folder)["turns"][0]["feedback"] is None
    assert not app.exception


def test_a_rating_that_cant_be_saved_says_so_and_keeps_the_reason(db_path, fake_agent, monkeypatch):
    from saber.app import history

    app = page("Ask")
    app.chat_input[0].set_value("First?").run()
    rate(app, db_path, 0, 0)

    def refuse(*args, **kwargs):
        raise PermissionError("file in use")

    with monkeypatch.context() as patch:
        patch.setattr(history, "save_chat", refuse)
        app.text_area[0].set_value("Wrong team").run()
        assert [error.value for error in app.error] == ["Your rating couldn't be saved."]
        assert app.text_area[0].value == "Wrong team" and not rating_lines(app)
        app.run()
        assert app.error  # still not saved, so it still says so
    assert "reason" not in saved_feedback(db_path)[0]
    next(b for b in app.button if b.label == "Save reason").click().run()
    assert saved_feedback(db_path)[0]["reason"] == "Wrong team" and not app.error
    assert not app.exception


@pytest.mark.parametrize("view", ["Ask", "Standings"])
def test_nothing_is_drawn_in_a_sidebar(db_path, fake_agent, view):
    app = page(view)
    assert len(app.sidebar) == 0
    assert bool([b for b in app.button if b.key == "ask_new_chat"]) == (view == "Ask")


def add_chat(db_path, question: str, days_ago: int = 0) -> str:
    """Save a made-up chat with one answer, last updated some days ago. Returns its id."""
    from saber.agent.loop import Usage
    from saber.app import history

    when = history.now() - timedelta(days=days_ago)
    turn = {"question": question, "text": f"Answer to: {question}", "steps": [], "usage": Usage()}
    chat_id = history.new_chat_id(when)
    folder = db_path.parent / "data" / "chats"
    history.save_chat(chat_id, [turn], [], created=when, updated=when, folder=folder)
    return chat_id


def listed_chats(app: AppTest) -> list[str]:
    """The titles under Chat history."""
    return [b.label for b in app.button if (b.key or "").startswith("ask_open_")]


@pytest.fixture
def phone(monkeypatch):
    """Make the page's browser say it is on a phone."""
    from streamlit.runtime.context import ContextProxy

    agent = "Mozilla/5.0 (Linux; Android 15) Chrome/140.0.0.0 Mobile Safari/537.36"
    monkeypatch.setattr(ContextProxy, "headers", {"User-Agent": agent})


def test_the_chat_history_groups_chats_and_older_ones_wait_for_a_toggle(db_path, fake_agent):
    add_chat(db_path, "Today?")
    add_chat(db_path, "Yesterday?", days_ago=1)
    for number in range(20):
        add_chat(db_path, f"Old {number}?", days_ago=5 + number)
    app = page("Ask")
    names = ("Today", "Yesterday", "Last 7 days", "Earlier")
    assert [c.value for c in app.caption if c.value in names] == list(names)
    assert listed_chats(app)[:3] == ["Today?", "Yesterday?", "Old 0?"]
    assert len(listed_chats(app)) == 20
    assert app.toggle(key="ask_show_older").label == "Show older chats (2)"
    app.toggle(key="ask_show_older").set_value(True).run()
    assert len(listed_chats(app)) == 22
    assert not app.exception


def test_the_chat_history_stays_when_a_chat_is_opened_or_deleted(db_path, fake_agent):
    first, second = add_chat(db_path, "First?"), add_chat(db_path, "Second?")
    app = page("Ask")
    app.button(key=f"ask_open_{first}").click().run()
    assert sorted(listed_chats(app)) == ["First?", "Second?"]
    assert replies(app) == ["Answer to: First?"]
    app.button(key=f"ask_delete_{second}").click().run()
    app.button(key=f"ask_delete_yes_{second}").click().run()
    assert listed_chats(app) == ["First?"]
    assert replies(app) == ["Answer to: First?"]  # another chat was deleted, not the open one
    assert not app.exception


def ask_columns(app: AppTest) -> list[str]:
    """What is in each column of Ask, from left to right (top to bottom on a phone)."""
    names = []
    for column in app.columns:
        if "##### Chat history" in [text.value for text in column.markdown]:
            names.append("history")
        elif "ask_new_chat" in [button.key for button in column.button]:
            names.append("conversation")
    return names


def test_the_chat_history_is_left_of_the_conversation(db_path, fake_agent):
    assert ask_columns(page("Ask")) == ["history", "conversation"]


def test_on_a_phone_the_chat_history_is_under_the_conversation(db_path, fake_agent, phone):
    chat_id = add_chat(db_path, "First?")
    app = page("Ask")
    assert ask_columns(app) == ["conversation", "history"]
    app.button(key=f"ask_open_{chat_id}").click().run()
    assert replies(app) == ["Answer to: First?"]
    assert not app.exception


@pytest.mark.parametrize(
    ("user_agent", "expected"),
    [
        ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Mobile/15E148 Safari/604.1", True),
        ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140.0.0.0 Safari/537.36", False),
        (None, False),
    ],
)
def test_a_phone_is_known_by_what_its_browser_says(user_agent, expected):
    from saber.app import chat

    assert chat.is_phone(user_agent) is expected


def test_a_chat_that_cant_be_opened_keeps_the_current_one(db_path, fake_agent):
    broken = add_chat(db_path, "Broken?")
    app = page("Ask")
    app.chat_input[0].set_value("Current?").run()
    path = db_path.parent / "data" / "chats" / f"{broken}.json"
    path.write_text("{", encoding="utf-8")  # it broke after the list was drawn
    app.button(key=f"ask_open_{broken}").click().run()
    assert [error.value for error in app.error] == ["This chat couldn't be opened."]
    assert replies(app) == ["Answer to: Current?"]
    app.chat_input[0].set_value("More?").run()
    assert not app.error
    assert replies(app) == ["Answer to: Current?", "Answer to: More?"]
    assert not app.exception


def test_an_open_chat_is_still_open_after_a_visit_to_explore(db_path, fake_agent):
    chat_id = add_chat(db_path, "First?")
    app = page("Ask")
    app.button(key=f"ask_open_{chat_id}").click().run()
    open_tab(app, "Standings")
    assert replies(app) == []
    open_tab(app, "Ask")
    assert replies(app) == ["Answer to: First?"]
    assert not app.exception


def test_each_delete_button_names_its_chat_and_the_confirm_step_says_where_it_goes(
    db_path, fake_agent
):
    chat_id = add_chat(db_path, "First?")
    app = page("Ask")
    assert app.button(key=f"ask_delete_{chat_id}").help == "Delete: First?"
    app.button(key=f"ask_delete_{chat_id}").click().run()
    assert "First?" in [text.value for text in app.markdown]
    where = "It leaves this list. A copy stays in data/chats/deleted, with any ratings."
    assert where in [caption.value for caption in app.caption]
    assert not app.exception
