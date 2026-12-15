"""FanGraphs against Lahman, the FanGraphs half of check 4 (design doc section 10).

Run with: uv run pytest -m data
"""

import pytest

from saber.config import SEASON, get_settings
from saber.db import connect

pytestmark = pytest.mark.data

BATTING = ("home_runs", "walks", "strikeouts")
PITCHING = ("outs_pitched", "home_runs_allowed", "walks_allowed", "pitcher_strikeouts")


@pytest.fixture
def con():
    db_path = get_settings().db_path
    if not db_path.exists():
        pytest.skip(f"{db_path} does not exist; run `uv run saber load` first")
    with connect(db_path, read_only=True) as connection:
        yield connection


@pytest.mark.parametrize(("table", "stats"), [("batting", BATTING), ("pitching", PITCHING)])
def test_player_counts_match_lahman(con, table, stats):
    """Every player, including any that only one source has."""
    sums = ", ".join(f"sum({stat}) as {stat}" for stat in stats)
    differs = " or ".join(f"l.{stat} is distinct from f.{stat}" for stat in stats)
    query = f"""
        with l as (
            select p.fangraphs_id, {sums}
            from analytics.fct_{table}_season as s
            join analytics.dim_players as p using (player_id)
            where s.season = $1
            group by all
        ),
        f as (select * from staging.fangraphs_{table} where season = $1)
        select fangraphs_id from l full join f using (fangraphs_id) where {differs}
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_plate_appearances_match_retrosheet(con):
    """Both count times reached on interference, unlike Lahman, with one known exception."""
    query = """
        with g as (
            select p.fangraphs_id, sum(b.plate_appearances) as plate_appearances
            from analytics.fct_batting_game as b
            join analytics.dim_players as p using (player_id)
            where b.season = $1
            group by all
        ),
        f as (select * from staging.fangraphs_batting where season = $1)
        select fangraphs_id, g.plate_appearances - f.plate_appearances
        from g full join f using (fangraphs_id)
        where g.plate_appearances is distinct from f.plate_appearances
    """
    # FanGraphs leaves out Dominic Canzone's interference in game KCA202509180 (Sep 18, 2025).
    assert con.execute(query, [SEASON]).fetchall() == [("26438", 1)]


@pytest.mark.parametrize("table", ["batting", "pitching"])
def test_every_player_is_matched_on_both_ids(con, table):
    query = f"""
        select f.fangraphs_id from staging.fangraphs_{table} as f
        left join analytics.dim_players as p using (fangraphs_id)
        where p.player_id is null or p.mlb_id is distinct from f.mlb_id
    """
    assert con.execute(query).fetchall() == []


def test_fip_matches_the_published_formula(con):
    """FIP is this formula plus one constant a season, so the difference is the same for all."""
    query = """
        with l as (
            select player_id, sum(outs_pitched) as outs,
                13 * sum(home_runs_allowed) + 3 * (sum(walks_allowed) + sum(hit_batters))
                    - 2 * sum(pitcher_strikeouts) as points
            from analytics.fct_pitching_season where season = $1 group by player_id
        )
        select max(f.fip - 3 * points / outs) - min(f.fip - 3 * points / outs),
            avg(f.fip - 3 * points / outs)
        from l join analytics.fct_advanced_pitching_season as f using (player_id)
        where f.season = $1 and outs > 0
    """
    spread, constant = con.execute(query, [SEASON]).fetchone()
    assert spread < 0.001
    assert 2.5 < constant < 3.5


def test_war_adds_up_to_the_league_total(con):
    """FanGraphs shares out 1,000 WAR over a full season."""
    query = """
        select sum(fwar) from (
            select fwar from analytics.fct_advanced_batting_season where season = $1
            union all
            select fwar from analytics.fct_advanced_pitching_season where season = $1
        )
    """
    assert con.execute(query, [SEASON]).fetchone()[0] == pytest.approx(1000, abs=1)
