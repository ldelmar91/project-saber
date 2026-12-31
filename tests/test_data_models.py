"""Checks on the staging and analytics tables. Run with: uv run pytest -m data"""

import pytest

from saber.config import SEASON, get_settings
from saber.db import connect

pytestmark = pytest.mark.data

# `create table as select` can't declare a primary key, so these tests check each key instead.
KEYS = {
    "staging.lahman_batting": "season, lahman_player_id, stint",
    "staging.lahman_pitching": "season, lahman_player_id, stint",
    "staging.lahman_fielding": "season, lahman_player_id, stint, position",
    "staging.lahman_teams": "season, lahman_team_id",
    "staging.lahman_people": "lahman_player_id",
    "staging.retrosheet_games": "game_id",
    "staging.retrosheet_team_games": "game_id, team_id",
    "staging.retrosheet_batting": "game_id, team_id, player_id",
    "staging.retrosheet_pitching": "game_id, team_id, player_id",
    "staging.chadwick_people": "retrosheet_id",
    "staging.retrosheet_plays": "game_id, play_number",
    "staging.fangraphs_batting": "season, fangraphs_id",
    "staging.fangraphs_pitching": "season, fangraphs_id",
    "staging.fangraphs_constants": "season",
    "staging.fangraphs_park_factors": "season, team_nickname",
    "staging.mlb_teams": "season, mlb_team_id",
    "staging.mlb_schedule_games": "game_pk",
    "staging.game_matches": "game_id, game_pk",
    "staging.game_crosswalk": "game_id",
    "staging.savant_pitches": "game_pk, at_bat_number, pitch_number",
    "staging.savant_fielding": "game_date, mlb_id, position",
    "staging.savant_baserunning": "season, mlb_id",
    "staging.plate_appearance_crosswalk": "game_id, at_bat_number",
    "staging.mlb_player_links": "mlb_id",
    "staging.mlb_season_teams": "season, team_id",
    "staging.mlb_games": "game_id",
    "staging.mlb_pitching": "game_id, team_id, player_id",
    "staging.mlb_batting": "game_id, team_id, player_id",
    "staging.mlb_team_games": "game_id, team_id",
    "staging.unmatched_ids": "season, mlb_id",
    "analytics.dim_players": "player_id",
    "analytics.dim_teams": "season, team_id",
    "analytics.fct_batting_season": "season, player_id, stint",
    "analytics.fct_pitching_season": "season, player_id, stint",
    "analytics.fct_fielding_season": "season, player_id, stint, position",
    "analytics.fct_team_season": "season, team_id",
    "analytics.fct_games": "game_id",
    "analytics.fct_team_game": "game_id, team_id",
    "analytics.fct_batting_game": "game_id, team_id, player_id",
    "analytics.fct_pitching_game": "game_id, team_id, player_id",
    "analytics.fct_plays": "game_id, play_number",
    "analytics.fct_pitches": "game_id, at_bat_number, pitch_number",
    "analytics.source_coverage": "season, source",
    "analytics.season_sources": "season",
    "analytics.fct_batting_season_totals": "season, player_id, team_id",
    "analytics.fct_pitching_season_totals": "season, player_id, team_id",
    "analytics.fct_team_season_totals": "season, team_id",
    "analytics.season_constants": "season",
    "analytics.park_factors": "season, team_id",
    "analytics.league_baselines": "season, league",
    "analytics.win_expectancy": (
        "season, home_team_id, inning, is_bottom, home_score_difference, outs, bases"
    ),
    "analytics.fct_play_wpa": "game_id, play_number",
    "analytics.leverage_index": "season, inning, is_bottom, home_score_difference, outs, bases",
    "analytics.fct_framing_game": "game_id, catcher_id, pitcher_id",
    "analytics.fct_pitcher_war_game": "game_id, team_id, player_id",
    "analytics.fct_runner_advances": "game_id, play_number, runner_id",
    "analytics.fct_fielding_runs_game": "game_id, team_id, player_id, position",
    "analytics.fct_batter_war_game": "game_id, team_id, player_id",
}
ROWS = {  # for the 2025 season (design doc section 7)
    "staging.mlb_teams": 30,
    "staging.game_crosswalk": 2430,
    "analytics.dim_teams": 30,
    "analytics.fct_batting_season": 1692,
    "analytics.fct_pitching_season": 1015,
    "analytics.fct_fielding_season": 2244,
    "analytics.fct_team_season": 30,
    "analytics.fct_games": 2430,
    "analytics.fct_team_game": 4860,
    "analytics.fct_batting_game": 71550,
    "analytics.fct_pitching_game": 20868,
    "analytics.fct_plays": 189311,
    "analytics.fct_pitches": 712528,
    "analytics.fct_batting_season_totals": 1692,
    "analytics.fct_pitching_season_totals": 1015,
    "analytics.fct_team_season_totals": 30,
    "analytics.season_constants": 1,
    "analytics.park_factors": 30,
    "analytics.league_baselines": 2,
    "analytics.win_expectancy": 302400,  # 30 parks, 10 innings, 2 halves, 21 scores, 24 situations
    "analytics.fct_play_wpa": 189311,
    "analytics.leverage_index": 9600,
    "analytics.fct_framing_game": 21287,
    "analytics.fct_pitcher_war_game": 20868,
    "analytics.fct_runner_advances": 31562,
    "analytics.fct_fielding_runs_game": 45645,
    "analytics.fct_batter_war_game": 71550,
}


@pytest.fixture
def con():
    db_path = get_settings().db_path
    if not db_path.exists():
        pytest.skip(f"{db_path} does not exist; run `uv run saber load` first")
    with connect(db_path, read_only=True) as connection:
        yield connection


def test_every_table_has_a_key_check(con):
    tables = con.execute(
        "select schema_name || '.' || table_name from duckdb_tables() "
        "where schema_name in ('staging', 'analytics')"
    ).fetchall()
    assert {name for (name,) in tables} == set(KEYS)


@pytest.mark.parametrize(("table", "key"), KEYS.items())
def test_keys_are_unique_and_filled_in(con, table, key):
    blank = " or ".join(f"{column} is null" for column in key.split(", "))
    query = f"select {key} from {table} group by {key} having count(*) > 1 or {blank}"
    assert con.execute(query).fetchall() == []


@pytest.mark.parametrize(("table", "rows"), ROWS.items())
def test_row_counts(con, table, rows):
    query = f"select count(*) from {table} where season = ?"
    assert con.execute(query, [SEASON]).fetchone() == (rows,)


def test_every_player_has_a_name_and_a_unique_id_in_each_source(con):
    assert (
        con.execute("select player_id from analytics.dim_players where player_name = ''").fetchall()
        == []
    )
    for column in ("lahman_player_id", "mlb_id", "fangraphs_id", "bbref_id"):
        query = f"select count(*) - count(distinct {column}) from analytics.dim_players"
        assert con.execute(query).fetchone() == (0,), column


@pytest.mark.parametrize(
    "table",
    [
        "analytics.fct_batting_season",
        "analytics.fct_pitching_season",
        "analytics.fct_fielding_season",
        "analytics.fct_batting_game",
        "analytics.fct_pitching_game",
    ],
)
def test_every_player_and_team_has_a_dimension_row(con, table):
    query = f"""
        select f.player_id, f.team_id
        from {table} as f
        left join analytics.dim_players as p on p.player_id = f.player_id
        left join analytics.dim_teams as t on t.season = f.season and t.team_id = f.team_id
        where p.player_id is null or t.team_id is null
    """
    assert con.execute(query).fetchall() == []


@pytest.mark.parametrize(
    ("table", "column"),
    [
        ("fct_team_season", "team_id"),
        ("fct_team_game", "team_id"),
        ("fct_team_game", "opponent_team_id"),
        ("fct_games", "home_team_id"),
        ("fct_games", "away_team_id"),
        ("fct_games", "winning_team_id"),
        ("fct_games", "losing_team_id"),
        ("fct_plays", "batting_team_id"),
        ("fct_plays", "fielding_team_id"),
    ],
)
def test_every_team_code_has_a_dimension_row(con, table, column):
    query = f"""
        select f.{column}
        from analytics.{table} as f
        left join analytics.dim_teams as t on t.season = f.season and t.team_id = f.{column}
        where t.team_id is null
    """
    assert con.execute(query).fetchall() == []


def test_pitchers_of_record_match_their_game_lines(con):
    query = """
        with from_games as (
            select game_id, winning_pitcher_id as winner, losing_pitcher_id as loser,
                save_pitcher_id as saver
            from analytics.fct_games
        ),
        from_lines as (
            select game_id, max(player_id) filter (where wins = 1) as winner,
                max(player_id) filter (where losses = 1) as loser,
                max(player_id) filter (where saves = 1) as saver
            from analytics.fct_pitching_game group by game_id
        )
        select * from from_games except select * from from_lines
    """
    assert con.execute(query).fetchall() == []


def test_2025_has_no_known_gaps(con):
    query = """
        select source, unmatched_players, games_without_box_score, games_without_play_by_play,
            unmatched_games
        from analytics.source_coverage where season = ? order by source
    """
    rows = con.execute(query, [SEASON]).fetchall()
    assert rows == [
        ("fangraphs", 0, None, None, None),
        ("lahman", 0, None, None, None),
        ("retrosheet", 0, 0, 0, None),
        ("savant", 0, None, None, 0),
    ]


def test_plate_appearances_differ_from_retrosheet_only_by_interference(con):
    """The season formula misses times reached on interference, and nothing else."""
    query = """
        with season_lines as (
            select player_id, team_id, sum(plate_appearances) as pa
            from analytics.fct_batting_season where season = $1 group by all
        ),
        games as (
            select player_id, team_id, sum(plate_appearances - reached_on_interference) as pa
            from analytics.fct_batting_game where season = $1 group by all
        )
        select * from season_lines as s full join games as g using (player_id, team_id)
        where s.pa is distinct from g.pa
    """
    assert con.execute(query, [SEASON]).fetchall() == []
