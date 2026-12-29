"""Checks on the Savant pitches. Run with: uv run pytest -m data"""

import pytest

from saber.config import SEASON, get_settings
from saber.db import connect

pytestmark = pytest.mark.data


@pytest.fixture
def con():
    db_path = get_settings().db_path
    if not db_path.exists():
        pytest.skip(f"{db_path} does not exist; run `uv run saber load` first")
    with connect(db_path, read_only=True) as connection:
        yield connection


def test_every_game_and_player_matches(con):
    """Validation checks 5 and 6 (design doc section 10)."""
    query = """
        select games, unmatched_games, unmatched_players
        from analytics.source_coverage where season = ? and source = 'savant'
    """
    assert con.execute(query, [SEASON]).fetchone() == (2430, 0, 0)
    query = """
        select count(*) from analytics.fct_pitches
        where batter_id is null or pitcher_id is null or batting_team_id is null
    """
    assert con.execute(query).fetchone() == (0,)


def test_results_match_retrosheet_in_every_game(con):
    """Plate appearances, home runs, strikeouts and walks, by game, batter and pitcher.

    The sources differ when a player is replaced during a plate appearance (18 times in 2025).
    Savant credits whoever finished it. Retrosheet follows the scoring rules: a strikeout goes to
    the batter who left with two strikes, and a walk to the pitcher who left behind in the count.
    The query applies those rules to Savant, and then nothing may differ.
    """
    query = """
        with last_pitch as (
            select game_id, at_bat_number, batting_team_id, batter_id, pitcher_id,
                plate_appearance_result as result
            from analytics.fct_pitches
            where plate_appearance_result <> 'truncated_pa'
        ),
        entered as (  -- the count when each player's part of the plate appearance began
            select game_id, at_bat_number, batter_id, pitcher_id,
                first_value(batter_id) over at_bat as left_batter_id,
                first_value(pitcher_id) over at_bat as left_pitcher_id,
                balls_before, strikes_before
            from analytics.fct_pitches
            window at_bat as (partition by game_id, at_bat_number order by pitch_number)
            -- Only the pitches where somebody new came in.
            qualify batter_id <> lag(batter_id) over at_bat
                or pitcher_id <> lag(pitcher_id) over at_bat
        ),
        credited as (
            select l.game_id, l.batting_team_id, l.result,
                coalesce(b.left_batter_id, l.batter_id) as batter_id,
                coalesce(p.left_pitcher_id, l.pitcher_id) as pitcher_id
            from last_pitch as l
            left join entered as b
                on b.game_id = l.game_id and b.at_bat_number = l.at_bat_number
                and b.batter_id = l.batter_id and b.left_batter_id <> b.batter_id
                and l.result like 'strikeout%' and b.strikes_before = 2
            left join entered as p
                on p.game_id = l.game_id and p.at_bat_number = l.at_bat_number
                and p.pitcher_id = l.pitcher_id and p.left_pitcher_id <> p.pitcher_id
                and l.result in ('walk', 'intent_walk')
                and (p.balls_before = 3 or (p.balls_before = 2 and p.strikes_before < 2))
        ),
        savant as (
            select game_id, batting_team_id, batter_id, pitcher_id,
                count(*) as pa,
                count(*) filter (where result = 'home_run') as hr,
                count(*) filter (where result like 'strikeout%') as so,
                count(*) filter (where result in ('walk', 'intent_walk')) as bb
            from credited group by all
        ),
        retrosheet as (
            select game_id, batting_team_id, batter_id, pitcher_id,
                sum(plate_appearances) as pa, sum(home_runs) as hr, sum(strikeouts) as so,
                sum(walks) as bb
            from analytics.fct_plays group by all
        )
        select game_id, batter_id, pitcher_id, s.pa, r.pa, s.hr, r.hr, s.so, r.so, s.bb, r.bb
        from savant as s
        full join retrosheet as r using (game_id, batting_team_id, batter_id, pitcher_id)
        where coalesce(s.pa, 0) <> coalesce(r.pa, 0)
            or coalesce(s.hr, 0) <> coalesce(r.hr, 0)
            or coalesce(s.so, 0) <> coalesce(r.so, 0)
            or coalesce(s.bb, 0) <> coalesce(r.bb, 0)
        order by all
    """
    assert con.execute(query).fetchall() == []


def test_only_balls_in_play_have_contact_stats(con):
    query = """
        select count(*) from analytics.fct_pitches
        where (exit_velocity is not null and pitch_result <> 'in_play')
            or (exit_velocity is null) <> (is_hard_hit is null)
    """
    assert con.execute(query).fetchone() == (0,)
    query = """
        select count(*) filter (where exit_velocity is null) / count(*)
        from analytics.fct_pitches where pitch_result = 'in_play'
    """
    assert con.execute(query).fetchone()[0] < 0.01


def test_every_plate_appearance_links_to_its_play(con):
    """The batters agree except where a strikeout is charged to the one who left (3 times)."""
    query = """
        select
            count(*),
            count(distinct (p.game_id, p.play_number)),
            count(*) filter (where p.batter_id <> r.batter_id),
            count(*) filter (where p.batter_id <> r.batter_id and r.strikeouts = 0),
            (select sum(plate_appearances) from analytics.fct_plays where season = $1)
        from analytics.fct_pitches as p
        inner join analytics.fct_plays as r using (game_id, play_number)
        where p.season = $1
    """
    links, plays, other_batter, not_strikeouts, total = con.execute(query, [SEASON]).fetchone()
    assert links == plays == total
    assert (other_batter, not_strikeouts) == (3, 0)


@pytest.mark.parametrize(
    ("name", "xwoba", "exit_velocity", "hard_hit"),
    [
        ("Shohei Ohtani", 0.425, 94.9, 58.7),
        ("Luis Arraez", 0.303, 86.1, 16.7),  # bunts often, which Savant leaves out
    ],
)
def test_formulas_match_savants_leaderboards(con, name, xwoba, exit_velocity, hard_hit):
    """Two batters, looked up on Dec 15, 2026. A one-time check covered every player."""
    query = """
        select
            round(sum(expected_woba_value) / sum(expected_woba_denominator), 3),
            round(avg(exit_velocity) filter (where not is_bunt), 1),
            round(100 * sum(is_hard_hit) / count(*) filter (where pitch_result = 'in_play'), 1)
        from analytics.fct_pitches as p
        inner join analytics.dim_players as d on d.player_id = p.batter_id
        where d.player_name = ? and p.season = ?
    """
    assert con.execute(query, [name, SEASON]).fetchone() == (xwoba, exit_velocity, hard_hit)


# Savant's rule for whiff rate: foul tips and missed bunts are misses, and every bunt is a swing.
WHIFFS = (
    "swinging_strike",
    "swinging_strike_blocked",
    "foul_tip",
    "missed_bunt",
    "bunt_foul_tip",
)
SWINGS = (*WHIFFS, "foul", "foul_bunt", "hit_into_play")


@pytest.mark.parametrize(
    ("role", "player_id", "whiff_rate"),
    [
        ("pitcher", "skubt001", 32.5),
        ("pitcher", "skenp001", 30.1),
        ("batter", "judga001", 34.6),
        ("batter", "arral001", 5.3),
    ],
)
def test_whiff_rate_matches_savants_leaderboards(con, role, player_id, whiff_rate):
    """Values from Savant's custom leaderboard for 2025, looked up Dec 28, 2026."""
    ours = con.execute(
        f"""
        select round(100.0 * count(*) filter (where pitch_description in {WHIFFS}) / count(*), 1)
        from analytics.fct_pitches
        where season = ? and {role}_id = ? and pitch_description in {SWINGS}
        """,
        [SEASON, player_id],
    ).fetchone()[0]
    assert ours == pytest.approx(whiff_rate)


def test_fielding_covers_every_out_retrosheet_has(con):
    """Every fielder's outs match by day and position, so no day is missing or cut short."""
    query = """
        with savant as (
            select d.player_id, f.game_date, f.position, f.outs_played
            from staging.savant_fielding as f
            left join analytics.dim_players as d on d.mlb_id = f.mlb_id
            where f.season = $1 and f.outs_played > 0
        ),
        retrosheet as (
            select player_id, game_date, position, sum(outs_played) as outs_played
            from analytics.fct_fielding_runs_game
            where season = $1
            group by player_id, game_date, position
            having sum(outs_played) > 0
        )
        select count(*), count(*) filter (where s.outs_played is distinct from r.outs_played)
        from savant as s
        full join retrosheet as r using (player_id, game_date, position)
    """
    rows, different = con.execute(query, [SEASON]).fetchone()
    assert rows > 40_000 and different == 0


def test_fielding_runs_average_zero_at_each_position(con):
    query = """
        select position from analytics.fct_fielding_runs_game where season = $1
        group by position having abs(sum(fielding_runs)) > 0.01
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_no_fielding_runs_are_lost_between_savants_days_and_our_games(con):
    query = """
        select
            (select sum(range_runs + arm_runs + throwing_runs + blocking_runs)
             from staging.savant_fielding where season = $1)
            - (select sum(range_runs + arm_runs + throwing_runs + blocking_runs)
               from analytics.fct_fielding_runs_game where season = $1)
    """
    assert abs(con.execute(query, [SEASON]).fetchone()[0]) < 1e-6
