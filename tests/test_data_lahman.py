"""Checks on the loaded Lahman tables. Run with: uv run pytest -m data"""

import pytest

from saber.config import SEASON, SEASON_GAMES, get_settings
from saber.db import connect

pytestmark = pytest.mark.data


@pytest.fixture
def con():
    db_path = get_settings().db_path
    if not db_path.exists():
        pytest.skip(f"{db_path} does not exist; run `uv run saber load` first")
    with connect(db_path, read_only=True) as connection:
        yield connection


def test_team_records_balance(con):
    row = con.execute(
        "select count(*), sum(W), sum(L) from raw.lahman_teams where season = ?", [SEASON]
    ).fetchone()
    assert row == (30, SEASON_GAMES, SEASON_GAMES)


def test_player_home_runs_add_up_to_team_totals(con):
    query = """
        with players as (
            select teamID, sum(HR) as hr from raw.lahman_batting where season = $1 group by teamID
        )
        select t.teamID, t.HR, p.hr
        from raw.lahman_teams as t
        left join players as p on p.teamID = t.teamID
        where t.season = $1 and t.HR is distinct from p.hr
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_every_player_has_one_retrosheet_id(con):
    query = """
        with season_players as (
            select playerID from raw.lahman_batting where season = $1
            union select playerID from raw.lahman_pitching where season = $1
            union select playerID from raw.lahman_fielding where season = $1
        ),
        shared_ids as (
            select retroID from raw.lahman_people
            where retroID is not null group by retroID having count(*) > 1
        )
        select s.playerID, p.retroID
        from season_players as s
        left join raw.lahman_people as p on p.playerID = s.playerID
        where p.retroID is null or p.retroID in (select retroID from shared_ids)
    """
    assert con.execute(query, [SEASON]).fetchall() == []
