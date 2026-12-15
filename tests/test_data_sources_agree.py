"""Lahman season totals against Retrosheet game totals. Run with: uv run pytest -m data

These are validation checks 1 and 2 (design doc section 10), on the analytics tables. The season
and game tables use the same column names, so each shared stat is listed once.
"""

import pytest

from saber.config import SEASON, SEASON_GAMES, get_settings
from saber.db import connect

pytestmark = pytest.mark.data

BATTING = (
    "at_bats", "runs", "hits", "doubles", "triples", "home_runs", "runs_batted_in",
    "stolen_bases", "caught_stealing", "walks", "intentional_walks", "strikeouts", "hit_by_pitch",
    "sacrifice_hits", "sacrifice_flies", "grounded_into_double_plays",
)  # fmt: skip
PITCHING = (
    "games_started", "games_finished", "complete_games", "wins", "losses", "saves",
    "outs_pitched", "batters_faced", "hits_allowed", "runs_allowed", "earned_runs",
    "home_runs_allowed", "walks_allowed", "intentional_walks_allowed", "pitcher_strikeouts",
    "hit_batters", "wild_pitches", "balks", "sacrifice_hits_allowed", "sacrifice_flies_allowed",
)  # fmt: skip
TEAMS = (
    "wins", "losses", "runs", "at_bats", "hits", "doubles", "triples", "home_runs", "walks",
    "strikeouts", "stolen_bases", "caught_stealing", "hit_by_pitch", "sacrifice_flies",
    "outs_pitched", "hits_allowed", "runs_allowed", "home_runs_allowed", "walks_allowed",
    "pitcher_strikeouts", "errors", "double_plays",
)  # fmt: skip


@pytest.fixture
def con():
    db_path = get_settings().db_path
    if not db_path.exists():
        pytest.skip(f"{db_path} does not exist; run `uv run saber load` first")
    with connect(db_path, read_only=True) as connection:
        yield connection


def sums(stats):
    return ", ".join(f"sum({stat}) as {stat}" for stat in stats)


def differs(stats):
    return " or ".join(f"s.{stat} is distinct from g.{stat}" for stat in stats)


def test_final_records_match_the_game_results(con):
    """Check 1: records rebuilt from each game's winner and loser, not from the team lines."""
    query = """
        with results as (
            select winning_team_id as team_id, 1 as wins, 0 as losses
            from analytics.fct_games where season = $1
            union all
            select losing_team_id, 0, 1 from analytics.fct_games where season = $1
        ),
        records as (
            select team_id, sum(wins) as wins, sum(losses) as losses from results group by team_id
        ),
        season_lines as (select * from analytics.fct_team_season where season = $1)
        select team_id
        from season_lines as s full join records as g using (team_id)
        where s.wins is distinct from g.wins or s.losses is distinct from g.losses
    """
    assert con.execute(query, [SEASON]).fetchall() == []
    totals = "select count(*), sum(wins), sum(losses) from analytics.fct_team_season where season=?"
    assert con.execute(totals, [SEASON]).fetchone() == (30, SEASON_GAMES, SEASON_GAMES)


@pytest.mark.parametrize(("table", "stats"), [("batting", BATTING), ("pitching", PITCHING)])
def test_player_totals_match(con, table, stats):
    """Check 2: each player's games and stats by team, including players only one source has."""
    query = f"""
        with s as (
            select player_id, team_id, sum(games) as games, {sums(stats)}
            from analytics.fct_{table}_season where season = $1 group by all
        ),
        g as (
            select player_id, team_id, count(distinct game_id) as games, {sums(stats)}
            from analytics.fct_{table}_game where season = $1 group by all
        )
        select player_id, team_id from s full join g using (player_id, team_id)
        where {differs(("games", *stats))}
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_team_totals_match(con):
    """Check 2: each team's games and stats. Earned runs are checked separately below."""
    query = f"""
        with s as (select * from analytics.fct_team_season where season = $1),
        g as (
            select team_id, count(*) as games, {sums(TEAMS)}
            from analytics.fct_team_game where season = $1 group by team_id
        )
        select team_id from s full join g using (team_id) where {differs(("games", *TEAMS))}
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_team_totals_match_its_pitchers(con):
    """Saves, complete games and earned runs: Lahman's team figures are the pitchers' sums.

    Retrosheet's own team earned runs can be lower. Errors are judged separately for each
    reliever, so pitchers can be charged with more earned runs than the team (design doc
    section 5).
    """
    query = """
        with g as (
            select
                team_id,
                sum(saves) as saves,
                sum(complete_games) as complete_games,
                sum(earned_runs) as pitcher_earned_runs
            from analytics.fct_pitching_game where season = $1 group by team_id
        ),
        team_lines as (
            select team_id, sum(team_earned_runs) as team_earned_runs
            from analytics.fct_team_game where season = $1 group by team_id
        )
        select s.team_id
        from analytics.fct_team_season as s
        left join g using (team_id)
        left join team_lines as t using (team_id)
        where s.season = $1 and (
            s.saves is distinct from g.saves
            or s.complete_games is distinct from g.complete_games
            or s.pitcher_earned_runs is distinct from g.pitcher_earned_runs
            or t.team_earned_runs is null
            or t.team_earned_runs > s.pitcher_earned_runs
        )
    """
    assert con.execute(query, [SEASON]).fetchall() == []


@pytest.mark.parametrize(
    ("table", "stats"),
    [
        ("batting", (*BATTING, "plate_appearances")),
        ("pitching", ("outs_pitched", "hits_allowed", "runs_allowed", "walks_allowed")),
    ],
)
def test_player_lines_add_up_to_the_team_line_in_every_game(con, table, stats):
    query = f"""
        with s as (select * from analytics.fct_team_game where season = $1),
        g as (
            select game_id, team_id, {sums(stats)}
            from analytics.fct_{table}_game where season = $1 group by all
        )
        select game_id, team_id from s full join g using (game_id, team_id)
        where {differs(stats)}
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_every_game_has_two_team_lines_that_match_its_score(con):
    query = """
        select g.game_id
        from analytics.fct_games as g
        left join analytics.fct_team_game as h
            on h.game_id = g.game_id and h.team_id = g.home_team_id and h.is_home
        left join analytics.fct_team_game as a
            on a.game_id = g.game_id and a.team_id = g.away_team_id and not a.is_home
        where h.runs is distinct from g.home_score
            or a.runs is distinct from g.away_score
            or (h.wins = 1) is distinct from (g.winning_team_id = g.home_team_id)
            or (a.wins = 1) is distinct from (g.winning_team_id = g.away_team_id)
    """
    assert con.execute(query).fetchall() == []


def test_chadwick_and_lahman_agree_on_each_player(con):
    """Both list a Baseball Reference ID, so a wrong Retrosheet ID match would show up here."""
    query = """
        select p.player_id
        from analytics.dim_players as p
        left join staging.chadwick_people as c on c.retrosheet_id = p.player_id
        where c.bbref_id is distinct from p.bbref_id
    """
    assert con.execute(query).fetchall() == []
