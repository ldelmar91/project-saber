"""Plays against the game tables, the plays half of check 4 (design doc section 10).

Run with: uv run pytest -m data
"""

import pytest

from saber.config import SEASON, get_settings
from saber.db import connect

pytestmark = pytest.mark.data

BATTING = (
    "plate_appearances", "at_bats", "hits", "doubles", "triples", "home_runs", "runs_batted_in",
    "walks", "intentional_walks", "strikeouts", "hit_by_pitch", "sacrifice_hits",
    "sacrifice_flies", "grounded_into_double_plays", "reached_on_interference",
)  # fmt: skip
PITCHING = {  # column in fct_pitching_game -> total from fct_plays
    "batters_faced": "sum(plate_appearances)",
    "outs_pitched": "sum(outs_after - outs_before)",
    "hits_allowed": "sum(hits)",
    "doubles_allowed": "sum(doubles)",
    "triples_allowed": "sum(triples)",
    "home_runs_allowed": "sum(home_runs)",
    "walks_allowed": "sum(walks)",
    "intentional_walks_allowed": "sum(intentional_walks)",
    "pitcher_strikeouts": "sum(strikeouts)",
    "hit_batters": "sum(hit_by_pitch)",
    "sacrifice_hits_allowed": "sum(sacrifice_hits)",
    "sacrifice_flies_allowed": "sum(sacrifice_flies)",
}


@pytest.fixture
def con():
    db_path = get_settings().db_path
    if not db_path.exists():
        pytest.skip(f"{db_path} does not exist; run `uv run saber load` first")
    with connect(db_path, read_only=True) as connection:
        yield connection


def test_runs_match_the_final_scores(con):
    """Every game, including any without plays."""
    query = """
        with p as (
            select game_id, sum(runs) filter (where is_bottom) as home,
                sum(runs) filter (where not is_bottom) as away
            from analytics.fct_plays where season = $1 group by game_id
        ),
        g as (select * from analytics.fct_games where season = $1)
        select game_id from p full join g using (game_id)
        where p.home is distinct from g.home_score or p.away is distinct from g.away_score
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_score_before_each_play_is_the_runs_so_far(con):
    query = """
        with running as (
            select batting_team_score_before as before,
                sum(runs) over (
                    partition by game_id, batting_team_id order by play_number
                ) - runs as so_far
            from analytics.fct_plays
        )
        select count(*) from running where before is distinct from so_far
    """
    assert con.execute(query).fetchone() == (0,)


def test_batting_lines_match(con):
    """Every batter in every game. Players who only ran or fielded have zeros, not plays."""
    sums = ", ".join(f"sum({stat}) as {stat}" for stat in BATTING)
    differs = " or ".join(f"coalesce(p.{s}, 0) is distinct from g.{s}" for s in BATTING)
    query = f"""
        with p as (
            select game_id, batting_team_id as team_id, batter_id as player_id, {sums}
            from analytics.fct_plays where season = $1 group by all
        ),
        g as (select * from analytics.fct_batting_game where season = $1)
        select game_id, player_id from p full join g using (game_id, team_id, player_id)
        where {differs}
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_pitching_lines_match(con):
    """Every pitcher in every game. Three in 2025 entered a game but have no play, only zeros."""
    sums = ", ".join(f"{total} as {stat}" for stat, total in PITCHING.items())
    differs = " or ".join(f"coalesce(p.{s}, 0) is distinct from g.{s}" for s in PITCHING)
    query = f"""
        with p as (
            select game_id, fielding_team_id as team_id, pitcher_id as player_id, {sums}
            from analytics.fct_plays where season = $1 group by all
        ),
        g as (select * from analytics.fct_pitching_game where season = $1)
        select game_id, player_id from p full join g using (game_id, team_id, player_id)
        where {differs}
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_reached_with_no_out_made_means_what_it_says(con):
    """Broader than errors: Retrosheet calls it b_roe (design doc section 5)."""
    query = """
        with p as (
            select game_id, batter_id as player_id, sum(
                plate_appearances - hits - walks - hit_by_pitch - reached_on_interference
            ) filter (where outs_after = outs_before) as reached
            from analytics.fct_plays where season = $1 group by all
        )
        select game_id, player_id
        from analytics.fct_batting_game as g left join p using (game_id, player_id)
        where g.season = $1 and coalesce(p.reached, 0) is distinct from g.reached_with_no_out_made
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_outs_and_bases_carry_over_within_a_half_inning(con):
    """Each play starts where the last one ended. The exception is an extra inning's runner."""
    query = """
        with chained as (
            select outs_before, bases_before, inning,
                lag(outs_after) over half as last_outs, lag(bases_after) over half as last_bases
            from analytics.fct_plays
            window half as (partition by game_id, inning, is_bottom order by play_number)
        )
        select count(*) from chained
        where outs_before <> coalesce(last_outs, 0)
            or bases_before <> coalesce(last_bases, if(inning > 9, '_2_', '___'))
    """
    assert con.execute(query).fetchone() == (0,)


@pytest.mark.parametrize("column", ["batter_id", "pitcher_id"])
def test_every_player_has_a_dimension_row(con, column):
    query = f"""
        select distinct {column} from analytics.fct_plays as f
        left join analytics.dim_players as p on p.player_id = f.{column}
        where p.player_id is null
    """
    assert con.execute(query).fetchall() == []


def test_batter_side_and_pitcher_hand_are_always_known(con):
    query = """
        select count(*) from analytics.fct_plays
        where batter_side not in ('L', 'R') or pitcher_hand not in ('L', 'R')
            or batter_side is null or pitcher_hand is null
    """
    assert con.execute(query).fetchone() == (0,)


def test_every_game_table_uses_the_day_the_game_started(con):
    """A suspended game counts on one day everywhere (design doc section 5)."""
    tables = con.execute("""
        select a.table_name from information_schema.columns as a
        inner join information_schema.columns as b using (table_schema, table_name)
        where table_schema = 'analytics' and a.column_name = 'game_date'
            and b.column_name = 'game_id' and table_name <> 'fct_games'
    """).fetchall()
    assert len(tables) >= 10
    for (table,) in tables:
        query = f"""
            select count(*) from analytics.{table} as t
            inner join analytics.fct_games as g using (game_id)
            where t.game_date is distinct from g.game_date
        """
        assert con.execute(query).fetchone() == (0,), table
