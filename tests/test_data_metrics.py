"""The Tier 1 metrics on the loaded 2025 season. Run with: uv run pytest -m data

Expected values are the Baseball Reference lookups from check 7 (Dec 15, 2026).
"""

import pytest

from saber import metrics
from saber.config import SEASON, SEASON_GAMES, get_settings
from saber.db import connect

pytestmark = pytest.mark.data

COUNTING = ("games", "hits", "home_runs", "walks", "strikeouts")


@pytest.fixture(scope="module")
def con():
    db_path = get_settings().db_path
    if not db_path.exists():
        pytest.skip(f"{db_path} does not exist; run `uv run saber load` first")
    with connect(db_path, read_only=True) as connection:
        yield connection


def find(rows, name, team_id=None):
    found = [r for r in rows if r["player_name"] == name and r["team_id"] == team_id]
    assert len(found) == 1, found
    return found[0]


def test_lahman_is_complete_for_2025(con):
    row = con.execute(
        "select * exclude (season) from analytics.season_sources where season = ?", [SEASON]
    ).fetchone()
    assert row == (True, "lahman", 30, 30, 4860, 4860)


def test_2025_season_lines_come_from_lahman(con):
    for lines in (
        metrics.batting_season_lines(con, SEASON, SEASON),
        metrics.pitching_season_lines(con, SEASON, SEASON),
    ):
        assert {line["source"] for line in lines} == {"lahman"}


@pytest.mark.parametrize(
    ("team_id", "counts", "rates"),
    [
        (None, (163, 729, 153, 35, 109, 112, 192), (0.252, 0.372, 0.479)),
        ("BOS", (73, 334, 74, 15, 58, 56, 76), (0.272, 0.401, 0.504)),
        ("SFN", (90, 395, 79, 20, 51, 56, 116), (0.236, 0.347, 0.460)),
    ],
)
def test_traded_batter_season_line(con, team_id, counts, rates):
    """Rafael Devers: G, PA, H, HR, RBI, BB and SO, then AVG, OBP and SLG."""
    lines = metrics.batting_season_lines(con, SEASON, SEASON, by_team=team_id is not None)
    line = find(lines, "Rafael Devers", team_id)
    columns = ("games", "plate_appearances", "hits", "home_runs", "runs_batted_in", "walks")
    columns += ("strikeouts", "batting_average", "on_base_percentage", "slugging_percentage")
    assert tuple(line[c] for c in columns) == counts + rates
    if team_id is None:
        assert line["teams"] == "Boston Red Sox, San Francisco Giants"


@pytest.mark.parametrize(
    ("team_id", "counts", "rates"),
    [
        (None, (72, 7, 6, 32, 210, 16, 19, 80), (2.06, 1.10)),
        ("MIN", (49, 6, 4, 16, 148, 11, 18, 53), (2.01, 1.18)),
        ("PHI", (23, 1, 2, 16, 62, 5, 1, 27), (2.18, 0.92)),
    ],
)
def test_traded_pitcher_season_line(con, team_id, counts, rates):
    """Jhoan Duran: G, W, L, SV, outs, ER, BB and SO, then ERA and WHIP."""
    lines = metrics.pitching_season_lines(con, SEASON, SEASON, by_team=team_id is not None)
    line = find(lines, "Jhoan Duran", team_id)
    columns = ("games", "wins", "losses", "saves", "outs_pitched", "earned_runs")
    columns += ("walks_allowed", "pitcher_strikeouts", "earned_run_average", "whip")
    assert tuple(line[c] for c in columns) == counts + rates


def test_whole_season_by_dates_matches_the_season_line(con):
    """The Retrosheet fallback path gives Lahman's numbers, apart from interference PA."""
    start, end = metrics.season_dates(con, SEASON)
    by_season = metrics.batting_season_lines(con, SEASON, SEASON)
    by_dates = metrics.batting_lines_by_dates(con, start, end)
    assert len(by_season) == len(by_dates)
    dates = {line["player_id"]: line for line in by_dates}
    for line in by_season:
        other = dates[line["player_id"]]
        assert tuple(line[c] for c in COUNTING) == tuple(other[c] for c in COUNTING)
        assert line["batting_average"] == other["batting_average"]
    extra = sum(dates[p]["plate_appearances"] for p in dates)
    extra -= sum(line["plate_appearances"] for line in by_season)
    assert extra == 88  # times reached on catcher's interference (design doc §5)


def test_season_standings(con):
    rows = metrics.standings(con, *metrics.season_dates(con, SEASON))
    assert len(rows) == 30
    assert sum(r["wins"] for r in rows) == sum(r["losses"] for r in rows) == SEASON_GAMES
    for division in {(r["league"], r["division"]) for r in rows}:
        leaders = [r for r in rows if (r["league"], r["division"]) == division]
        assert min(r["games_behind"] for r in leaders) == 0
    records = {r["team_name"]: (r["wins"], r["losses"]) for r in rows}
    assert records["Athletics"] == (76, 86)
    assert records["Tampa Bay Rays"] == (77, 85)
