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
    "analytics.dim_players": "player_id",
    "analytics.dim_teams": "season, team_id",
    "analytics.fct_batting_season": "season, player_id, stint",
    "analytics.fct_pitching_season": "season, player_id, stint",
    "analytics.fct_fielding_season": "season, player_id, stint, position",
    "analytics.fct_team_season": "season, team_id",
}
ROWS = {  # for the 2025 season (design doc section 7)
    "staging.retrosheet_games": 2430,
    "staging.retrosheet_team_games": 4860,
    "staging.retrosheet_batting": 71550,
    "staging.retrosheet_pitching": 20868,
    "analytics.dim_teams": 30,
    "analytics.fct_batting_season": 1692,
    "analytics.fct_pitching_season": 1015,
    "analytics.fct_fielding_season": 2244,
    "analytics.fct_team_season": 30,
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
        "staging.retrosheet_batting",
        "staging.retrosheet_pitching",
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


def test_plate_appearances_differ_from_retrosheet_only_by_interference(con):
    """The season formula misses times reached on interference, and nothing else."""
    query = """
        with season_lines as (
            select player_id, team_id, sum(plate_appearances) as pa
            from analytics.fct_batting_season where season = $1 group by all
        ),
        games as (
            select player_id, team_id, sum(plate_appearances - reached_on_interference) as pa
            from staging.retrosheet_batting where season = $1 group by all
        )
        select * from season_lines as s full join games as g using (player_id, team_id)
        where s.pa is distinct from g.pa
    """
    assert con.execute(query, [SEASON]).fetchall() == []
