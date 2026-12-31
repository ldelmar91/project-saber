"""The Tier 1 metrics on the loaded 2025 season. Run with: uv run pytest -m data

Expected values are the Baseball Reference lookups from check 7 (Dec 15, 2026).
"""

from datetime import date, timedelta

import pytest

from saber import metrics
from saber.config import SEASON, SEASON_GAMES, SQL_DIR, get_settings
from saber.db import connect

pytestmark = pytest.mark.data

SEASON_TABLES = (
    "16_season_sources",
    "17_fct_batting_season_totals",
    "18_fct_pitching_season_totals",
    "19_fct_team_season_totals",
)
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
    assert row == (True, "lahman", "retrosheet", 30, 30, 4860, 4860)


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


@pytest.mark.parametrize("day", [date(2025, 4, 8), date(2025, 7, 1), date(2025, 9, 28)])
def test_standings_by_date_match_the_standings(con, day):
    first, _ = metrics.season_dates(con, SEASON)
    keys = ("team_id", "wins", "losses", "games_behind")
    by_date = metrics.standings_by_date(con, first, day)
    assert len(by_date) == 30 * ((day - first).days + 1)
    last = {tuple(r[key] for key in keys) for r in by_date if r["standings_date"] == day}
    assert last == {tuple(r[key] for key in keys) for r in metrics.standings(con, first, day)}


def test_the_wild_card_race_by_date_matches_the_standings(con):
    first, last = metrics.season_dates(con, SEASON)
    keys = ("team_id", "is_division_leader", "wild_card_rank", "holds_wild_card")
    keys += ("wild_card_games_behind",)
    by_date = metrics.standings_by_date(con, first, last)
    days = [date(2025, 4, 8) + timedelta(days=9 * n) for n in range(20)]  # Apr 8 to Sep 26
    for day in [*days, date(2025, 7, 1), date(2025, 8, 15), last]:
        daily = [r for r in by_date if r["standings_date"] == day]
        table = metrics.standings(con, first, day, group_by="league")
        assert {tuple(r[k] for k in keys) for r in daily} == {
            tuple(r[k] for k in keys) for r in table
        }, day
    spots = {r["last_spot_above_500"] for r in daily if r["league"] == "NL"}
    assert spots == {4}  # the Reds and Mets, tied at 83-79


@pytest.fixture(scope="module")
def retrosheet_totals():
    """The season totals tables rebuilt from Retrosheet, as if Lahman weren't complete for 2025."""
    with connect(":memory:") as memory:
        memory.execute(f"attach '{get_settings().db_path}' as src (read_only)")
        memory.execute("create schema analytics")
        for table in (
            "fct_team_season", "fct_batting_season", "fct_pitching_season", "fct_team_game",
            "fct_batting_game", "fct_pitching_game", "dim_teams",
        ):  # fmt: skip
            memory.execute(f"create table analytics.{table} as from src.analytics.{table}")
        memory.execute(
            "create schema staging"
        )  # 16_season_sources checks which source has a season
        for table in ("mlb_games", "retrosheet_games"):
            memory.execute(f"create table staging.{table} as from src.staging.{table}")
        for name in SEASON_TABLES:
            memory.execute((SQL_DIR / "analytics" / f"{name}.sql").read_text(encoding="utf-8"))
            if name == "16_season_sources":
                memory.execute(
                    "update analytics.season_sources set season_totals_source = 'retrosheet'"
                )
        yield memory


@pytest.mark.parametrize(
    ("table", "key"),
    [
        ("fct_batting_season_totals", "season, player_id, team_id"),
        ("fct_pitching_season_totals", "season, player_id, team_id"),
        ("fct_team_season_totals", "season, team_id"),
    ],
)
def test_retrosheet_fallback_gives_lahmans_totals(retrosheet_totals, table, key):
    """Every row and stat agrees, apart from the source and the 88 interference PA."""
    differ = "exclude (source, plate_appearances)" if "batting" in table else "exclude (source)"
    ours, lahmans = f"select * {differ} from analytics.{table}", f"src.analytics.{table}"
    theirs = f"select * {differ} from {lahmans}"
    query = f"({ours} except {theirs}) union all ({theirs} except {ours})"
    assert retrosheet_totals.execute(query).fetchall() == []
    sources = f"select distinct source from analytics.{table}"
    assert retrosheet_totals.execute(sources).fetchall() == [("retrosheet",)]


def test_team_season_lines(con):
    lines = {line["team_name"]: line for line in metrics.team_season_lines(con, SEASON, SEASON)}
    assert len(lines) == 30
    athletics = lines["Athletics"]
    assert (athletics["wins"], athletics["losses"], athletics["runs"]) == (76, 86, 733)
    assert athletics["runs_allowed"] == 817


def test_known_2025_leaders(con):
    [raleigh] = metrics.batting_leaders(con, SEASON, "home_runs", league="AL", limit=1)
    assert (raleigh["player_name"], raleigh["value"]) == ("Cal Raleigh", 60)
    [skenes] = metrics.pitching_leaders(con, SEASON, "earned_run_average", limit=1)
    assert (skenes["player_name"], skenes["value"]) == ("Paul Skenes", 1.97)


@pytest.mark.parametrize("league", ["MLB", "AL", "NL"])
def test_season_and_whole_season_date_leaders_agree(con, league):
    start, end = metrics.season_dates(con, SEASON)
    pairs = [
        (metrics.batting_leaders, metrics.batting_leaders_by_dates, metrics.BATTING_LEADER_STATS),
        (
            metrics.pitching_leaders,
            metrics.pitching_leaders_by_dates,
            metrics.PITCHING_LEADER_STATS,
        ),
    ]
    for by_season, by_dates, stats in pairs:
        for stat in stats:
            season = by_season(con, SEASON, stat, league=league)
            dates = by_dates(con, start, end, stat, league=league)
            pick = ("rank", "player_id", "value")
            assert [tuple(r[c] for c in pick) for r in season] == [
                tuple(r[c] for c in pick) for r in dates
            ], (stat, league)


def test_known_2025_advanced_values(con):
    lines = {
        line["player_name"]: line for line in metrics.advanced_season_lines(con, SEASON, SEASON)
    }
    ohtani = lines["Shohei Ohtani"]  # a two-way player: his WAR is batting plus pitching
    assert (ohtani["batter_war"], ohtani["pitcher_war"], ohtani["war"]) == (7.3, 1.9, 9.3)
    assert (ohtani["woba"], ohtani["wrc_plus"]) == (0.418, 172)
    [judge] = metrics.advanced_leaders(con, SEASON, "war", limit=1)
    assert (judge["player_name"], judge["value"]) == ("Aaron Judge", 10.0)
    [skenes] = metrics.advanced_leaders(con, SEASON, "fip", limit=1)
    assert (skenes["player_name"], skenes["value"]) == ("Paul Skenes", 2.36)


def test_every_advanced_row_names_a_player_and_their_teams(con):
    lines = metrics.advanced_season_lines(con, SEASON, SEASON)
    assert len(lines) == len({line["player_id"] for line in lines})
    assert all(line["player_name"] and line["teams"] for line in lines)


@pytest.mark.parametrize(
    ("name", "xwoba", "exit_velocity", "hard_hit"),
    [
        ("Shohei Ohtani", 0.425, 94.9, 58.7),  # from Savant's leaderboards, as in test_data_savant
        ("Luis Arraez", 0.303, 86.1, 16.7),
    ],
)
def test_savant_lines_match_savants_leaderboards(con, name, xwoba, exit_velocity, hard_hit):
    start, end = metrics.season_dates(con, SEASON)
    for lines in (
        metrics.savant_season_lines(con, SEASON, SEASON),
        metrics.savant_lines_by_dates(con, start, end),
    ):
        [line] = [r for r in lines if r["player_name"] == name]
        assert (line["xwoba"], line["average_exit_velocity"]) == (xwoba, exit_velocity)
        assert line["hard_hit_rate"] == hard_hit


def test_ohtani_on_the_xwoba_leaderboard(con):
    rows = metrics.savant_leaders(con, SEASON, "xwoba")
    ohtani = next(r for r in rows if r["player_name"] == "Shohei Ohtani")
    assert (ohtani["value"], ohtani["source"], ohtani["counts_source"]) == (
        0.425,
        "savant",
        "lahman",
    )


@pytest.mark.parametrize("role", ["batter", "pitcher"])
@pytest.mark.parametrize("league", ["MLB", "AL", "NL"])
def test_savant_season_and_whole_season_date_leaders_agree(con, role, league):
    """Every qualified player agrees, apart from batters who qualify only by dates.

    Retrosheet's PA include catcher's interference and Lahman's don't, so a batter one PA short
    for the season (Addison Barger, 501 of 502) can qualify by dates.
    """
    start, end = metrics.season_dates(con, SEASON)
    season_pa = {
        line["player_id"]: line["plate_appearances"]
        for line in metrics.batting_season_lines(con, SEASON, SEASON)
    }
    everyone = 10_000
    for stat in metrics.SAVANT_LEADER_STATS:
        season = metrics.savant_leaders(con, SEASON, stat, role=role, league=league, limit=everyone)
        dates = metrics.savant_leaders_by_dates(
            con, start, end, stat, role=role, league=league, limit=everyone
        )
        in_season = {r["player_id"] for r in season}
        only_by_dates = [r for r in dates if r["player_id"] not in in_season]
        assert in_season <= {r["player_id"] for r in dates}
        for r in only_by_dates:
            assert role == "batter"
            assert season_pa[r["player_id"]] < r["qualifying_plate_appearances"]
            assert r["plate_appearances"] >= r["qualifying_plate_appearances"]
        values = [(r["player_id"], r["value"]) for r in dates if r["player_id"] in in_season]
        assert [(r["player_id"], r["value"]) for r in season] == values, (stat, league)


def test_2025_wild_card_race_with_ties_shown_as_ties(con):
    start, end = metrics.season_dates(con, SEASON)
    rows = {r["team_name"]: r for r in metrics.standings(con, start, end, group_by="league")}
    # The Yankees and Blue Jays tied for the AL East at 94-68, so one AL wild card is theirs.
    for team in ("New York Yankees", "Toronto Blue Jays"):
        assert rows[team]["is_division_leader"] and rows[team]["tied"]
    holders = {
        league: sorted(
            (r["wild_card_rank"], name, r["tied"])
            for name, r in rows.items()
            if r["league"] == league and r["holds_wild_card"]
        )
        for league in ("AL", "NL")
    }
    assert holders["AL"] == [
        (1, "Boston Red Sox", False),
        (2, "Detroit Tigers", True),
        (2, "Houston Astros", True),
    ]
    assert holders["NL"] == [
        (1, "Chicago Cubs", False),
        (2, "San Diego Padres", False),
        (3, "Cincinnati Reds", True),
        (3, "New York Mets", True),
    ]
    assert rows["San Francisco Giants"]["wild_card_games_behind"] == 2


def test_2025_only_ohtani_meets_the_two_way_rule(con):
    roles = metrics.player_roles(con, SEASON)
    assert [r["player_name"] for r in roles if r["role"] == "two_way"] == ["Shohei Ohtani"]
    by_name = {r["player_name"]: r["role"] for r in roles}
    assert (by_name["Javier Sanoja"], by_name["Trevor Rogers"]) == ("batter", "pitcher")


def test_statcast_lines_by_team_add_up_to_the_player_lines(con):
    for role in ("batter", "pitcher"):
        whole = metrics.savant_season_lines(con, SEASON, SEASON, role=role)
        split = metrics.savant_season_lines(con, SEASON, SEASON, role=role, by_team=True)
        assert sum(r["pitches"] for r in whole) == sum(r["pitches"] for r in split)
        assert len(split) > len(whole)  # traded players have a row per team
