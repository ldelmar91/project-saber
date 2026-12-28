"""Tests for the dashboard: which metric each view calls, how rows are shown, and the page."""

from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest
from test_metrics import add_game, add_team, build_season_tables, insert, lahman_batting

from saber import metrics
from saber.app import views
from saber.app.views import Period
from saber.db import connect, create_raw_tables
from saber.transform import run_transforms

APP = Path(views.__file__).with_name("dashboard.py")
START, END = date(2025, 5, 1), date(2025, 5, 31)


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


def test_a_period_describes_itself():
    assert Period(2025).describe() == "2025 season"
    assert Period(2025, START, END).describe() == "May 1 to May 31, 2025"


@pytest.fixture
def calls(monkeypatch):
    """Replace every metrics function with a fake that records its name and arguments."""
    seen = []
    names = [name for name in dir(metrics) if name.endswith(("_leaders", "_lines", "_by_dates"))]
    for name in [*names, "standings", "season_dates", "loaded_seasons"]:

        def fake(con, *args, _name=name, **kwargs):
            seen.append((_name, args, kwargs))
            if _name == "season_dates":
                return (date(2025, 3, 18), date(2025, 9, 28))
            return []

        monkeypatch.setattr(metrics, name, fake)
    return seen


@pytest.mark.parametrize(
    ("board", "period", "expected"),
    [
        ("Batting", Period(2025), ("batting_leaders", (2025, "home_runs"))),
        (
            "Batting",
            Period(2025, START, END),
            ("batting_leaders_by_dates", (START, END, "home_runs")),
        ),
        ("Pitching", Period(2025), ("pitching_leaders", (2025, "home_runs"))),
        (
            "Pitching",
            Period(2025, START, END),
            ("pitching_leaders_by_dates", (START, END, "home_runs")),
        ),
        ("Savant", Period(2025), ("savant_leaders", (2025, "home_runs"))),
        (
            "Savant",
            Period(2025, START, END),
            ("savant_leaders_by_dates", (START, END, "home_runs")),
        ),
    ],
)
def test_each_leaderboard_calls_its_metric_with_the_choices(calls, board, period, expected):
    views.leaders(None, board, period, "home_runs", league="AL", role="pitcher", limit=5)
    name, args, kwargs = calls[0]
    assert (name, args) == expected
    assert kwargs["league"] == "AL"
    assert kwargs["limit"] == 5
    assert kwargs.get("role", "pitcher") == "pitcher"


def test_fangraphs_leaders_are_mlb_wide_and_season_only(calls):
    views.leaders(None, "FanGraphs", Period(2025), "fwar", league="AL", limit=3)
    assert calls == [("advanced_leaders", (2025, "fwar"), {"limit": 3})]
    assert views.leagues("FanGraphs") == ("MLB",)
    with pytest.raises(ValueError, match="whole seasons only"):
        views.leaders(None, "FanGraphs", Period(2025, START, END), "fwar")
    with pytest.raises(ValueError, match="unknown board"):
        views.leaders(None, "Fielding", Period(2025), "errors")


def test_season_standings_use_the_loaded_seasons_dates(calls):
    views.standings(None, Period(2025))
    views.standings(None, Period(2025, START, END))
    standings_calls = [args for name, args, _ in calls if name == "standings"]
    assert standings_calls == [(date(2025, 3, 18), date(2025, 9, 28)), (START, END)]


def test_player_lines_leave_out_fangraphs_for_date_ranges(calls):
    assert set(views.player_lines(None, Period(2025))) == set(views.LINE_KINDS)
    by_dates = views.player_lines(None, Period(2025, START, END))
    assert "FanGraphs" not in by_dates
    assert {name for name, _, _ in calls} >= {"savant_lines_by_dates", "batting_lines_by_dates"}


LINES = {
    "Batting": [
        {"player_id": "smitj001", "player_name": "John Smith", "teams": "Alphas"},
        {"player_id": "smitj002", "player_name": "John Smith", "teams": "Betas"},
        {"player_id": "adama001", "player_name": "Ann Adams", "teams": "Alphas"},
    ],
    "Pitching": [{"player_id": "smitj002", "player_name": "John Smith", "teams": "Betas"}],
    "FanGraphs": [],
}


def test_players_are_told_apart_by_id_not_name():
    assert views.players(LINES) == [
        ("adama001", "Ann Adams (Alphas)"),
        ("smitj001", "John Smith (Alphas) [smitj001]"),
        ("smitj002", "John Smith (Betas) [smitj002]"),
    ]


def test_a_players_lines_leave_out_kinds_they_have_none_of():
    assert list(views.lines_for(LINES, "smitj002")) == ["Batting", "Pitching"]
    assert list(views.lines_for(LINES, "adama001")) == ["Batting"]


def test_columns_hide_ids_and_columns_empty_in_every_row():
    rows = [
        {"player_id": "x", "player_name": "Ann", "fip": None, "new_thing": 1},
        {"player_id": "y", "player_name": "Bo", "fip": None, "new_thing": 2},
    ]
    assert [(c.name, c.header) for c in views.columns(rows)] == [
        ("player_name", "Player"),
        ("new_thing", "New thing"),
    ]
    assert [c.name for c in views.columns(rows, hide=("player_name",))] == ["new_thing"]
    assert views.columns([]) == []


def test_a_leaderboard_shows_its_stat_once_where_value_is():
    row = {"rank": 1, "stat": "home_runs", "value": 60.0, "games": 159, "home_runs": 60}
    shown = views.columns([row], "home_runs")
    assert [(c.name, c.header) for c in shown] == [
        ("rank", "Rank"),
        ("home_runs", "HR"),
        ("games", "G"),
    ]
    row = {"rank": 1, "stat": "fip", "value": 2.36}  # no column of its own
    assert [(c.name, c.header, c.number_format) for c in views.columns([row], "fip")] == [
        ("rank", "Rank", None),
        ("value", "FIP", "%.2f"),
    ]


def test_the_caption_names_every_source():
    rows = [{"source": "fangraphs", "counts_source": "lahman"}, {"source": "fangraphs"}]
    assert views.sources(rows) == "Source: fangraphs; PA and outs from lahman"
    assert views.sources([{"source": "retrosheet"}]) == "Source: retrosheet"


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
    return path


def test_the_page_draws_every_tab_from_a_loaded_database(db_path):
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert not app.exception
    assert app.sidebar.selectbox[0].value == 2025  # the latest loaded season
    assert [tab.label for tab in app.tabs] == ["Standings", "Leaders", "Players"]
    assert any("AL East" in text.value for text in app.markdown)
    assert any("Source: retrosheet" in caption.value for caption in app.caption)

    player = next(box for box in app.selectbox if box.label == "Player")
    player.select("batta001").run()
    assert not app.exception
    assert any("Ann Batter" in header.value for header in app.subheader)

    show = next(radio for radio in app.sidebar.radio if radio.label == "Show")
    show.set_value("Date range").run()
    assert not app.exception
    next(radio for radio in app.radio if radio.label == "Leaderboard").set_value("FanGraphs").run()
    assert any("season totals only" in info.value for info in app.info)


def test_the_page_says_when_there_is_no_database(tmp_path, monkeypatch):
    monkeypatch.setenv("SABER_DB_PATH", str(tmp_path / "missing.duckdb"))
    app = AppTest.from_file(str(APP), default_timeout=30).run()
    assert "saber load" in app.error[0].value
