"""Lahman season totals against Retrosheet game totals. Run with: uv run pytest -m data

These compare raw tables. Once the analytics tables exist, the same checks move there
(design doc section 10, checks 1 and 2).
"""

import pytest

from saber.config import SEASON, get_settings
from saber.db import connect

pytestmark = pytest.mark.data

# Lahman column -> Retrosheet column.
BATTING = {
    "AB": "b_ab", "R": "b_r", "H": "b_h", "2B": "b_d", "3B": "b_t", "HR": "b_hr", "RBI": "b_rbi",
    "SB": "b_sb", "CS": "b_cs", "BB": "b_w", "SO": "b_k", "IBB": "b_iw", "HBP": "b_hbp",
    "SH": "b_sh", "SF": "b_sf", "GIDP": "b_gdp",
}  # fmt: skip
PITCHING = {
    "W": "wp", "L": "lp", "SV": "save", "GS": "p_gs", "GF": "p_gf", "CG": "p_cg",
    "IPouts": "p_ipouts", "H": "p_h", "R": "p_r", "ER": "p_er", "HR": "p_hr", "BB": "p_w",
    "SO": "p_k", "IBB": "p_iw", "WP": "p_wp", "HBP": "p_hbp", "BK": "p_bk", "BFP": "p_bfp",
    "SH": "p_sh", "SF": "p_sf",
}  # fmt: skip
TEAMS = {
    "W": "win", "L": "loss", "R": "b_r", "AB": "b_ab", "H": "b_h", "2B": "b_d", "3B": "b_t",
    "HR": "b_hr", "BB": "b_w", "SO": "b_k", "SB": "b_sb", "CS": "b_cs", "HBP": "b_hbp",
    "SF": "b_sf", "RA": "p_r", "IPouts": "p_ipouts", "HA": "p_h", "HRA": "p_hr", "BBA": "p_w",
    "SOA": "p_k", "E": "d_e", "DP": "d_dp",
}  # fmt: skip
GAMES = "season = $1 and stattype = 'value' and gametype in ('regular', 'playoff')"


@pytest.fixture
def con():
    db_path = get_settings().db_path
    if not db_path.exists():
        pytest.skip(f"{db_path} does not exist; run `uv run saber load` first")
    with connect(db_path, read_only=True) as connection:
        yield connection


@pytest.mark.parametrize(("table", "stats"), [("batting", BATTING), ("pitching", PITCHING)])
def test_player_totals_match(con, table, stats):
    """Every player's games and stats for each team, including players only one source has."""
    lahman = ", ".join(f'sum(b."{stat}") as "{stat}"' for stat in stats)
    # wp, lp, save and similar columns are blank when they don't apply, so a missing sum is 0.
    retrosheet = ", ".join(f'coalesce(sum("{col}"), 0) as "{stat}"' for stat, col in stats.items())
    differs = " or ".join(f'l."{stat}" is distinct from r."{stat}"' for stat in ("G", *stats))
    query = f"""
        with l as (
            select p.retroID as id, t.teamIDretro as team, sum(b.G) as "G", {lahman}
            from raw.lahman_{table} as b
            join raw.lahman_people as p on p.playerID = b.playerID
            join raw.lahman_teams as t on t.season = b.season and t.teamID = b.teamID
            where b.season = $1
            group by all
        ),
        r as (
            select id, team, count(distinct gid) as "G", {retrosheet}
            from raw.retrosheet_{table}
            where {GAMES}
            group by all
        )
        select id, team from l full join r using (id, team) where {differs}
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_team_totals_match(con):
    """Every team's games, record and stats. Earned runs are checked separately below."""
    totals = ", ".join(f'sum({col}) as "{stat}"' for stat, col in TEAMS.items())
    differs = " or ".join(f'l."{stat}" is distinct from r."{stat}"' for stat in ("G", *TEAMS))
    query = f"""
        with l as (select * from raw.lahman_teams where season = $1),
        r as (
            select team, count(*) as "G", {totals}
            from raw.retrosheet_teamstats where {GAMES} group by team
        )
        select l.teamID, r.team from l full join r on r.team = l.teamIDretro where {differs}
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_lahman_team_earned_runs_are_the_sum_of_its_pitchers(con):
    """Lahman adds up its pitchers; Retrosheet's team line can be lower.

    Errors are judged separately for each reliever, so pitchers can be charged with more earned
    runs than the team (design doc section 5). Team earned runs therefore differ between sources.
    """
    query = f"""
        with pitchers as (
            select team, sum(p_er) as er from raw.retrosheet_pitching where {GAMES} group by team
        ),
        team_lines as (
            select team, sum(p_er) as er from raw.retrosheet_teamstats where {GAMES} group by team
        )
        select l.teamID
        from raw.lahman_teams as l
        left join pitchers as p on p.team = l.teamIDretro
        left join team_lines as t on t.team = l.teamIDretro
        where l.season = $1 and (l.ER is distinct from p.er or t.er is null or t.er > l.ER)
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_every_player_is_in_the_chadwick_register(con):
    """Each player has one register row, with the MLB and FanGraphs IDs the other sources use."""
    query = """
        with season_players as (
            select playerID from raw.lahman_batting where season = $1
            union select playerID from raw.lahman_pitching where season = $1
            union select playerID from raw.lahman_fielding where season = $1
        )
        select p.playerID
        from season_players as s
        join raw.lahman_people as p on p.playerID = s.playerID
        left join raw.chadwick_people as c on c.key_retro = p.retroID
        group by p.playerID, p.bbrefID
        having count(*) > 1
            or count(c.key_mlbam) = 0
            or count(c.key_fangraphs) = 0
            or any_value(c.key_bbref) is distinct from p.bbrefID
    """
    assert con.execute(query, [SEASON]).fetchall() == []


@pytest.mark.parametrize("key", ["key_retro", "key_mlbam", "key_fangraphs", "key_bbref"])
def test_chadwick_ids_are_unique(con, key):
    """Joining on any of these IDs must not duplicate rows."""
    query = f"""
        select {key} from raw.chadwick_people
        where {key} is not null group by {key} having count(*) > 1
    """
    assert con.execute(query).fetchall() == []
