"""Validation check 7: a few facts looked up on Baseball Reference. Run with: uv run pytest -m data

Looked up on Dec 15, 2026. The cases are ones likely to expose a mistake: team codes that differ
between sources, players traded between leagues, and two players with the same name.
"""

import pytest

from saber.config import get_settings
from saber.db import connect

pytestmark = pytest.mark.data


@pytest.fixture
def con():
    db_path = get_settings().db_path
    if not db_path.exists():
        pytest.skip(f"{db_path} does not exist; run `uv run saber load` first")
    with connect(db_path, read_only=True) as connection:
        yield connection


@pytest.mark.parametrize(
    ("bbref_team_id", "expected"),
    [
        ("ATH", (76, 86, 4, 733, 817)),  # a new code since leaving Oakland
        ("TBR", (77, 85, 4, 714, 683)),  # Retrosheet's code is TBA
    ],
)
def test_team_records(con, bbref_team_id, expected):
    """Wins, losses, division rank, runs scored and runs allowed."""
    query = """
        select f.wins, f.losses, f.division_rank, f.runs, f.runs_allowed
        from analytics.fct_team_season as f
        inner join analytics.dim_teams as t using (season, team_id)
        where t.bbref_team_id = ? and f.season = 2025
    """
    assert con.execute(query, [bbref_team_id]).fetchall() == [expected]


@pytest.mark.parametrize(
    ("bbref_id", "team_id", "counts", "rates"),
    [
        # Traded from the AL to the NL; 163 games is right. None means both teams together.
        ("deverra01", None, (163, 729, 153, 35, 109, 112, 192), (0.252, 0.372, 0.479)),
        ("deverra01", "BOS", (73, 334, 74, 15, 58, 56, 76), (0.272, 0.401, 0.504)),
        ("deverra01", "SFN", (90, 395, 79, 20, 51, 56, 116), (0.236, 0.347, 0.460)),
        # The Athletics' Max Muncy, not the Dodgers' (muncyma01)
        ("muncyma02", None, (63, 220, 44, 9, 23, 10, 68), (0.214, 0.259, 0.379)),
    ],
)
def test_batter_seasons(con, bbref_id, team_id, counts, rates):
    """G, PA, H, HR, RBI, BB and SO, then AVG, OBP and SLG."""
    query = """
        select
            sum(games), sum(plate_appearances), sum(hits), sum(home_runs), sum(runs_batted_in),
            sum(walks), sum(strikeouts),
            round(sum(hits) / sum(at_bats), 3),
            round(
                (sum(hits) + sum(walks) + sum(hit_by_pitch))
                / (sum(at_bats) + sum(walks) + sum(hit_by_pitch) + sum(sacrifice_flies)), 3
            ),
            round(
                (sum(hits) + sum(doubles) + 2 * sum(triples) + 3 * sum(home_runs))
                / sum(at_bats), 3
            )
        from analytics.fct_batting_season as f
        inner join analytics.dim_players as p using (player_id)
        where p.bbref_id = $1 and f.season = 2025 and ($2 is null or f.team_id = $2)
    """
    assert con.execute(query, [bbref_id, team_id]).fetchone() == counts + rates


@pytest.mark.parametrize(
    ("team_id", "counts", "rates"),
    [
        (None, (72, 7, 6, 32, 210, 16, 19, 80), (2.06, 1.100)),
        ("MIN", (49, 6, 4, 16, 148, 11, 18, 53), (2.01, 1.176)),
        ("PHI", (23, 1, 2, 16, 62, 5, 1, 27), (2.18, 0.919)),
    ],
)
def test_traded_pitcher_season(con, team_id, counts, rates):
    """Jhoan Duran: G, W, L, SV, outs, ER, BB and SO, then ERA and WHIP."""
    query = """
        select
            sum(games), sum(wins), sum(losses), sum(saves), sum(outs_pitched), sum(earned_runs),
            sum(walks_allowed), sum(pitcher_strikeouts),
            round(27 * sum(earned_runs) / sum(outs_pitched), 2),
            round(3 * (sum(hits_allowed) + sum(walks_allowed)) / sum(outs_pitched), 3)
        from analytics.fct_pitching_season as f
        inner join analytics.dim_players as p using (player_id)
        where p.bbref_id = 'duranjh01' and f.season = 2025 and ($1 is null or f.team_id = $1)
    """
    assert con.execute(query, [team_id]).fetchone() == counts + rates
