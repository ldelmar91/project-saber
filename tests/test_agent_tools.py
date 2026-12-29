"""Tests for the agent's tools: their definitions, argument checks and what each returns.

Dispatch tests replace the metric functions with recorders, as the dashboard tests do; the rest
run on a small database file built from hand-made analytics rows.
"""

from datetime import date

import pytest
from test_metrics import (
    add_game,
    add_team,
    build_season_tables,
    game_batting,
    insert,
    lahman_batting,
)

from saber import metrics
from saber.agent import tools
from saber.agent.tools import ToolError, call_tool
from saber.db import connect, create_raw_tables
from saber.transform import run_transforms


@pytest.fixture
def db_path(tmp_path):
    """Two teams, two games, a batter with an accented name and two players with one name."""
    path = tmp_path / "saber.duckdb"
    with connect(path) as con:
        create_raw_tables(con)
        run_transforms(con)
        insert(
            con,
            "dim_players",
            {"player_id": "ramij001", "player_name": "José Ramírez", "bats": "B"},
            {"player_id": "muncm001", "player_name": "Max Muncy", "bats": "L"},
            {"player_id": "muncm002", "player_name": "Max Muncy", "bats": "R"},
        )
        add_team(con, 2025, "AAA", "Alphas")
        add_team(con, 2025, "BBB", "Betas")
        con.execute("update analytics.dim_teams set bbref_team_id = team_id")
        add_game(con, "AAA202504010", date(2025, 4, 1), "AAA", "BBB", home_won=True)
        add_game(con, "BBB202509280", date(2025, 9, 28), "BBB", "AAA", home_won=True)
        lahman_batting(con, 2025, "AAA", 1, player="ramij001", home_runs=30)
        game_batting(con, "AAA202504010", date(2025, 4, 1), "AAA", player="ramij001")
        lahman_batting(con, 2025, "BBB", 1, player="muncm001", home_runs=20)
        lahman_batting(con, 2025, "BBB", 1, player="muncm002", home_runs=10)
        build_season_tables(con)
    return path


# --- Definitions --------------------------------------------------------------------------


def test_there_are_seven_tier_1_tools_and_run_sql():
    names = [tool.name for tool in tools.TOOLS]
    assert names == [
        "seasons",
        "find_player",
        "standings",
        "leaders",
        "player_lines",
        "team_lines",
        "player_roles",
        "run_sql",
    ]


def test_every_definition_is_a_closed_json_schema_the_api_takes():
    for definition in tools.definitions():
        assert set(definition) == {"name", "description", "input_schema"}
        schema = definition["input_schema"]
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) <= set(schema["properties"])
        assert len(definition["description"]) > 40, definition["name"]


def test_definitions_come_out_the_same_every_time():
    assert tools.definitions() == tools.definitions()


def test_leaders_description_lists_every_stat():
    description = tools.TOOLS_BY_NAME["leaders"].description
    for stats in tools.LEADER_STATS.values():
        for stat in stats:
            assert stat in description


def test_period_tools_say_season_or_dates_not_both():
    """Regression: in the live check the agent sent a season and dates together to
    player_lines, which the tool refuses. The schema says so up front."""
    for name in ("standings", "leaders", "player_lines"):
        season = tools.TOOLS_BY_NAME[name].input_schema["properties"]["season"]
        assert "never both" in season["description"], name


# --- Argument checks ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "args", "message"),
    [
        ("no_such_tool", {}, "no tool called"),
        ("seasons", {"season": 2025}, "doesn't take"),
        ("find_player", {}, "needs"),
        ("leaders", {"category": "fielding", "stat": "errors"}, "must be one of"),
        ("standings", {"group_by": "conference"}, "must be one of"),
        ("standings", {"start_date": "2025-04-01"}, "both start_date and end_date"),
        (
            "standings",
            {"season": 2025, "start_date": "2025-04-01", "end_date": "2025-05-01"},
            "not both",
        ),
        ("standings", {"start_date": "April 1", "end_date": "2025-05-01"}, "YYYY-MM-DD"),
        ("standings", {"start_date": "2025-06-01", "end_date": "2025-05-01"}, "after end_date"),
        ("standings", {"season": 2019}, "2019 is not loaded"),
        (
            "standings",
            {"start_date": "2019-04-01", "end_date": "2019-05-01"},
            "No games are loaded",
        ),
    ],
)
def test_bad_arguments_say_what_to_fix(db_path, name, args, message):
    with pytest.raises(ToolError, match=message):
        call_tool(db_path, name, args)


# --- seasons and find_player --------------------------------------------------------------


def test_seasons_names_the_latest_and_its_dates(db_path):
    result = call_tool(db_path, "seasons", {})
    assert result["latest_season"] == 2025
    assert result["seasons"] == [
        {
            "season": 2025,
            "first_game": "2025-04-01",
            "last_game": "2025-09-28",
            "season_totals_source": "lahman",
        }
    ]


def test_find_player_ignores_case_and_accents(db_path):
    result = call_tool(db_path, "find_player", {"name": "jose ramirez"})
    assert [player["player_id"] for player in result["players"]] == ["ramij001"]
    assert result["players"][0]["seasons_and_teams"] == "2025 AAA"


def test_find_player_lists_every_player_with_the_name(db_path):
    result = call_tool(db_path, "find_player", {"name": "Muncy"})
    assert result["matches"] == 2
    assert [player["player_id"] for player in result["players"]] == ["muncm001", "muncm002"]
    assert {player["bats"] for player in result["players"]} == {"L", "R"}


def test_find_player_says_when_nothing_matches(db_path):
    result = call_tool(db_path, "find_player", {"name": "Babe Ruth"})
    assert result["players"] == []
    assert "No player" in result["note"]


def test_find_player_needs_two_letters(db_path):
    with pytest.raises(ToolError, match="two letters"):
        call_tool(db_path, "find_player", {"name": " M "})


def test_find_player_treats_like_wildcards_as_text(db_path):
    assert call_tool(db_path, "find_player", {"name": "%%"})["players"] == []


# --- Which metric each tool calls ---------------------------------------------------------


@pytest.fixture
def calls(monkeypatch):
    """Replace every metric with a recorder that returns one row naming the metric."""
    recorded = []
    for name in (
        "standings",
        "batting_leaders",
        "batting_leaders_by_dates",
        "pitching_leaders",
        "pitching_leaders_by_dates",
        "advanced_leaders",
        "advanced_leaders_by_dates",
        "savant_leaders",
        "savant_leaders_by_dates",
        "batting_season_lines",
        "batting_lines_by_dates",
        "pitching_season_lines",
        "pitching_lines_by_dates",
        "advanced_season_lines",
        "advanced_lines_by_dates",
        "savant_season_lines",
        "savant_lines_by_dates",
    ):

        def fake(con, *args, _name=name, **kwargs):
            recorded.append((_name, args, kwargs))
            return [{"player_id": "ramij001", "metric": _name}]

        monkeypatch.setattr(metrics, name, fake)
    return recorded


JULY = {"start_date": "2025-07-01", "end_date": "2025-07-31"}


@pytest.mark.parametrize(
    ("args", "metric", "positional"),
    [
        ({"category": "batting", "stat": "home_runs"}, "batting_leaders", (2025, "home_runs")),
        (
            {"category": "batting", "stat": "home_runs"} | JULY,
            "batting_leaders_by_dates",
            (date(2025, 7, 1), date(2025, 7, 31), "home_runs"),
        ),
        ({"category": "pitching", "stat": "whip"}, "pitching_leaders", (2025, "whip")),
        (
            {"category": "pitching", "stat": "saves"} | JULY,
            "pitching_leaders_by_dates",
            (date(2025, 7, 1), date(2025, 7, 31), "saves"),
        ),
        ({"category": "advanced", "stat": "wrc_plus"}, "advanced_leaders", (2025, "wrc_plus")),
        (
            {"category": "advanced", "stat": "fip"} | JULY,
            "advanced_leaders_by_dates",
            (date(2025, 7, 1), date(2025, 7, 31), "fip"),
        ),
        ({"category": "statcast", "stat": "xwoba"}, "savant_leaders", (2025, "xwoba")),
        (
            {"category": "statcast", "stat": "xwoba"} | JULY,
            "savant_leaders_by_dates",
            (date(2025, 7, 1), date(2025, 7, 31), "xwoba"),
        ),
    ],
)
def test_leaders_calls_the_metric_for_its_category_and_period(
    db_path, calls, args, metric, positional
):
    result = call_tool(db_path, "leaders", args)
    assert [(name, called) for name, called, _ in calls] == [(metric, positional)]
    assert result["rows"][0]["metric"] == metric


def test_calculated_leaders_take_a_league(db_path, calls):
    args = {"category": "advanced", "stat": "woba", "league": "NL"}
    call_tool(db_path, "leaders", args)
    call_tool(db_path, "leaders", args | JULY)
    assert [kwargs for _, _, kwargs in calls] == [{"league": "NL", "limit": 10}] * 2


def test_pitcher_war_leaders_take_dates_and_a_league(db_path, calls):
    args = {"category": "advanced", "stat": "pitcher_war", "league": "AL"}
    call_tool(db_path, "leaders", args | JULY)
    assert calls[0][0] == "advanced_leaders_by_dates"
    assert calls[0][2] == {"league": "AL", "limit": 10}


def test_leaders_pass_league_limit_and_role(db_path, calls):
    args = {"category": "statcast", "stat": "xwoba", "role": "pitcher", "league": "AL", "limit": 3}
    result = call_tool(db_path, "leaders", args)
    assert calls[0][2] == {"role": "pitcher", "league": "AL", "limit": 3}
    assert result["role"] == "pitcher"


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ({"category": "advanced", "stat": "fwar"} | JULY, "can't be cut by date"),
        ({"category": "advanced", "stat": "fwar", "league": "AL"}, "MLB-wide"),
        ({"category": "batting", "stat": "xwoba"}, "not a batting leader stat"),
        ({"category": "batting", "stat": "home_runs", "limit": 0}, "between 1 and 50"),
        ({"category": "batting", "stat": "home_runs", "limit": 500}, "between 1 and 50"),
    ],
)
def test_leaders_refuse_what_the_data_cannot_answer(db_path, calls, args, message):
    with pytest.raises(ToolError, match=message):
        call_tool(db_path, "leaders", args)
    assert calls == []


@pytest.mark.parametrize(
    ("args", "metric"),
    [
        ({"kind": "batting"}, "batting_season_lines"),
        ({"kind": "batting"} | JULY, "batting_lines_by_dates"),
        ({"kind": "pitching"}, "pitching_season_lines"),
        ({"kind": "pitching"} | JULY, "pitching_lines_by_dates"),
        ({"kind": "advanced"}, "advanced_season_lines"),
        ({"kind": "advanced"} | JULY, "advanced_lines_by_dates"),
        ({"kind": "statcast"}, "savant_season_lines"),
        ({"kind": "statcast"} | JULY, "savant_lines_by_dates"),
    ],
)
def test_player_lines_call_the_metric_for_their_kind_and_period(db_path, calls, args, metric):
    result = call_tool(db_path, "player_lines", {"player_ids": ["ramij001"]} | args)
    assert [name for name, _, _ in calls] == [metric]
    assert result["row_count"] == 1


def test_advanced_player_lines_split_by_team(db_path, calls):
    args = {"player_ids": ["ramij001"], "kind": "advanced", "by_team": True}
    call_tool(db_path, "player_lines", args)
    call_tool(db_path, "player_lines", args | JULY)
    assert [kwargs for _, _, kwargs in calls] == [{"by_team": True}] * 2


def test_player_lines_need_one_to_25_players(db_path, calls):
    with pytest.raises(ToolError, match="between 1 and 25"):
        call_tool(db_path, "player_lines", {"player_ids": [], "kind": "batting"})


def test_standings_use_the_seasons_own_dates(db_path, calls):
    result = call_tool(db_path, "standings", {"group_by": "league"})
    assert calls == [("standings", (date(2025, 4, 1), date(2025, 9, 28)), {"group_by": "league"})]
    assert result["period"] == {
        "season": 2025,
        "start_date": "2025-04-01",
        "end_date": "2025-09-28",
    }


# --- Results on real metric rows ----------------------------------------------------------


def test_player_lines_keep_only_the_players_asked_for_and_name_the_rest(db_path):
    result = call_tool(
        db_path, "player_lines", {"player_ids": ["muncm002", "nobod001"], "kind": "batting"}
    )
    assert [row["player_id"] for row in result["rows"]] == ["muncm002"]
    assert result["rows"][0]["home_runs"] == 10
    assert result["no_line_for"] == ["nobod001"]


def test_leaders_return_ranked_rows_with_their_source(db_path):
    result = call_tool(db_path, "leaders", {"category": "batting", "stat": "home_runs"})
    assert [row["player_name"] for row in result["rows"]][:2] == ["José Ramírez", "Max Muncy"]
    assert result["rows"][0]["source"] == "lahman"
    assert result["period"] == {"season": 2025}


def test_team_lines_filter_by_code_and_refuse_unknown_codes(db_path):
    result = call_tool(db_path, "team_lines", {"team_codes": ["aaa"]})
    assert [row["team_code"] for row in result["rows"]] == ["AAA"]
    with pytest.raises(ToolError, match="Unknown team codes"):
        call_tool(db_path, "team_lines", {"team_codes": ["ZZZ"]})


def test_player_roles_default_to_listing_two_way_players(db_path):
    result = call_tool(db_path, "player_roles", {})
    assert result["rows"] == []
    result = call_tool(db_path, "player_roles", {"player_ids": ["ramij001"]})
    assert [row["role"] for row in result["rows"]] == ["batter"]


def test_results_are_json_safe_and_capped(db_path, monkeypatch):
    monkeypatch.setattr(tools, "MAX_TOOL_ROWS", 1)
    result = call_tool(db_path, "leaders", {"category": "batting", "stat": "home_runs"})
    assert result["row_count"] == 3
    assert len(result["rows"]) == 1
    assert "first 1 rows" in result["note"]


# --- run_sql ------------------------------------------------------------------------------


def test_run_sql_returns_rows_and_the_sql_it_ran(db_path):
    result = call_tool(
        db_path, "run_sql", {"query": "select count(*) as n from analytics.fct_games;"}
    )
    assert result["rows"] == [[2]]
    assert result["sql"] == "select count(*) as n from analytics.fct_games"


def test_run_sql_turns_a_rejection_into_a_tool_error(db_path):
    with pytest.raises(ToolError, match="Only analytics tables"):
        call_tool(db_path, "run_sql", {"query": "select * from raw.lahman_people"})


def test_tools_cannot_write(db_path):
    with pytest.raises(ToolError):
        call_tool(db_path, "run_sql", {"query": "delete from analytics.fct_games"})
    assert call_tool(db_path, "run_sql", {"query": "select count(*) from analytics.fct_games"})[
        "rows"
    ] == [[2]]
