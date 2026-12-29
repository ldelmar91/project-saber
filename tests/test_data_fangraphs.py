"""FanGraphs against Lahman, the FanGraphs half of check 4 (design doc section 10),
and the constants behind the calculated stats.

Run with: uv run pytest -m data
"""

import csv

import pytest

from saber import metrics
from saber.config import SEASON, get_settings
from saber.db import connect
from saber.sources import fangraphs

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
            select p.fangraphs_id, sum(s.outs_pitched) as outs,
                13 * sum(home_runs_allowed) + 3 * (sum(walks_allowed) + sum(hit_batters))
                    - 2 * sum(pitcher_strikeouts) as points
            from analytics.fct_pitching_season as s
            join analytics.dim_players as p using (player_id)
            where s.season = $1
            group by p.fangraphs_id
        )
        select max(f.fip - 3 * points / outs) - min(f.fip - 3 * points / outs),
            avg(f.fip - 3 * points / outs)
        from l join staging.fangraphs_pitching as f using (fangraphs_id)
        where f.season = $1 and outs > 0
    """
    spread, constant = con.execute(query, [SEASON]).fetchone()
    assert spread < 0.001
    assert 2.5 < constant < 3.5


def test_war_adds_up_to_the_league_total(con):
    """FanGraphs shares out 1,000 WAR over a full season, and so does Saber."""
    published = """
        select sum(WAR) from (
            select fwar as WAR from staging.fangraphs_batting where season = $1
            union all
            select fwar as WAR from staging.fangraphs_pitching where season = $1
        )
    """
    ours = """
        select (select sum(batter_war) from analytics.fct_batter_war_game where season = $1)
            + (select sum(pitcher_war) from analytics.fct_pitcher_war_game where season = $1)
    """
    for query in (published, ours):
        assert con.execute(query, [SEASON]).fetchone()[0] == pytest.approx(1000, abs=1)


def test_every_team_has_a_park_factor(con):
    """FanGraphs gives nicknames, so this catches a team whose name didn't match."""
    query = """
        select t.team_id, p.team_id, p.park_factor
        from (select * from analytics.dim_teams where season = $1) as t
        full join (select * from analytics.park_factors where season = $1) as p
            on p.team_id = t.team_id
        where t.team_id is null or p.team_id is null or p.park_factor not between 0.8 and 1.25
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_our_league_averages_match_the_constants(con):
    """Our plays and FanGraphs' weights give FanGraphs' league wOBA and runs per PA."""
    query = """
        select
            (
                c.walk_weight * (sum(p.walks) - sum(p.intentional_walks))
                + c.hit_by_pitch_weight * sum(p.hit_by_pitch)
                + c.single_weight * sum(p.singles) + c.double_weight * sum(p.doubles)
                + c.triple_weight * sum(p.triples) + c.home_run_weight * sum(p.home_runs)
            ) / (
                sum(p.at_bats) + sum(p.walks) - sum(p.intentional_walks)
                + sum(p.sacrifice_flies) + sum(p.hit_by_pitch)
            ) - c.league_woba,
            sum(p.runs) / sum(p.plate_appearances) - c.runs_per_plate_appearance
        from analytics.fct_plays as p
        join analytics.season_constants as c using (season)
        where season = $1
        group by c.league_woba, c.runs_per_plate_appearance, c.walk_weight,
            c.hit_by_pitch_weight, c.single_weight, c.double_weight, c.triple_weight,
            c.home_run_weight
    """
    assert con.execute(query, [SEASON]).fetchone() == pytest.approx((0, 0), abs=0.00001)


def test_league_baselines_sit_either_side_of_the_mlb_average(con):
    query = """
        select min(b.wrc_per_plate_appearance) < any_value(c.runs_per_plate_appearance),
            max(b.wrc_per_plate_appearance) > any_value(c.runs_per_plate_appearance),
            max(abs(b.wrc_per_plate_appearance - c.runs_per_plate_appearance)) < 0.005
        from analytics.league_baselines as b
        join analytics.season_constants as c using (season)
        where season = $1
    """
    assert con.execute(query, [SEASON]).fetchone() == (True, True, True)


# Our column: FanGraphs' column in the cached file, how many places we show, the largest gap
# allowed (design doc section 10, check 8), and how much to multiply FanGraphs' value by.
PUBLISHED_BATTING = {
    "woba": ("wOBA", 3, 0.001, 1),
    "wrc_plus": ("wRC+", 0, 2, 1),
    "isolated_power": ("ISO", 3, 0.001, 1),
    "babip": ("BABIP", 3, 0.001, 1),
    "walk_rate": ("BB%", 1, 0.1, 100),
    "strikeout_rate": ("K%", 1, 0.1, 100),
    "walks_per_strikeout": ("BB/K", 2, 0.01, 1),
}
PUBLISHED_PITCHING = {
    "fip": ("FIP", 2, 0.01, 1),
    "pitcher_babip": ("BABIP", 3, 0.001, 1),
    "pitcher_walk_rate": ("BB%", 1, 0.1, 100),
    "pitcher_strikeout_rate": ("K%", 1, 0.1, 100),
}


@pytest.mark.parametrize(
    ("table", "stats", "counted", "minimum"),
    [
        ("batting", PUBLISHED_BATTING, "plate_appearances", 100),
        ("pitching", PUBLISHED_PITCHING, "outs_pitched", 60),
    ],
)
def test_calculated_stats_match_the_published_values(con, table, stats, counted, minimum):
    """Check 8: batters with 100 or more PA, pitchers with 20 or more innings."""
    path = fangraphs.season_file(get_settings().raw_dir, SEASON, table)
    if not path.exists():
        pytest.skip(f"{path} is missing")
    with path.open(encoding="utf-8", newline="") as file:
        published = {row["playerid"]: row for row in csv.DictReader(file)}
    ids = dict(con.execute("select player_id, fangraphs_id from analytics.dim_players").fetchall())
    lines = [
        line
        for line in metrics.advanced_season_lines(con, SEASON, SEASON)
        if (line[counted] or 0) >= minimum
    ]
    assert len(lines) > 400
    misses = []
    for line in lines:
        for ours, (theirs, places, limit, scale) in stats.items():
            expected = round(scale * float(published[ids[line["player_id"]]][theirs]), places)
            if abs(line[ours] - expected) > limit + 1e-9:
                misses.append((line["player_name"], ours, line[ours], expected))
    assert misses == []


@pytest.mark.parametrize(
    ("table", "ours", "counted", "minimum", "average", "worst"),
    [
        ("batting", "wpa", "plate_appearances", 100, 0.10, 0.75),
        ("pitching", "pitcher_wpa", "outs_pitched", 60, 0.07, 0.70),
    ],
)
def test_wpa_is_close_to_the_published_values(con, table, ours, counted, minimum, average, worst):
    """Check 8. FanGraphs' win-expectancy tables are licensed, so WPA comes close, not equal."""
    path = fangraphs.season_file(get_settings().raw_dir, SEASON, table)
    if not path.exists():
        pytest.skip(f"{path} is missing")
    with path.open(encoding="utf-8", newline="") as file:
        published = {row["playerid"]: row["WPA"] for row in csv.DictReader(file)}
    ids = dict(con.execute("select player_id, fangraphs_id from analytics.dim_players").fetchall())
    gaps = {
        line["player_name"]: abs(line[ours] - float(published[ids[line["player_id"]]]))
        for line in metrics.advanced_season_lines(con, SEASON, SEASON)
        if (line[counted] or 0) >= minimum
    }
    assert len(gaps) > 400
    assert sum(gaps.values()) / len(gaps) <= average
    assert max(gaps.values()) <= worst, max(gaps, key=gaps.get)


@pytest.mark.parametrize(
    ("table", "model", "ours", "counted", "minimum", "average", "worst", "total"),
    [
        (
            "pitching", "fct_pitcher_war_game", "pitcher_war", "outs_pitched",
            60, 0.04, 0.30, 430,
        ),
        (
            "batting", "fct_batter_war_game", "batter_war", "plate_appearances",
            100, 0.06, 0.65, 570,
        ),
    ],
)  # fmt: skip
def test_war_is_close_to_the_published_values(
    con, table, model, ours, counted, minimum, average, worst, total
):
    """Check 9. The league totals are 430 wins for pitchers and 570 for batters."""
    path = fangraphs.season_file(get_settings().raw_dir, SEASON, table)
    if not path.exists():
        pytest.skip(f"{path} is missing")
    with path.open(encoding="utf-8", newline="") as file:
        published = {row["playerid"]: float(row["WAR"]) for row in csv.DictReader(file)}
    query = f"""
        select p.fangraphs_id, p.player_name, sum({ours}), sum({counted})
        from analytics.{model} as w
        join analytics.dim_players as p using (player_id)
        where w.season = $1
        group by p.fangraphs_id, p.player_name
    """
    lines = con.execute(query, [SEASON]).fetchall()
    assert sum(war for _, _, war, _ in lines) == pytest.approx(total)
    gaps = {
        name: abs(war - published[fangraphs_id])
        for fangraphs_id, name, war, count in lines
        if (count or 0) >= minimum
    }
    assert len(gaps) > 400
    assert sum(gaps.values()) / len(gaps) <= average
    assert max(gaps.values()) <= worst, max(gaps, key=gaps.get)


def test_each_games_wpa_adds_up_to_half_a_win(con):
    query = """
        select g.game_id
        from analytics.fct_games as g
        left join analytics.fct_play_wpa as w using (game_id)
        where g.season = $1
        group by g.game_id, g.home_score, g.away_score
        having sum(w.home_win_expectancy_after - w.home_win_expectancy_before) is null
            or abs(
                sum(w.home_win_expectancy_after - w.home_win_expectancy_before)
                - 0.5 * sign(g.home_score - g.away_score)
            ) > 1e-9
    """
    assert con.execute(query, [SEASON]).fetchall() == []


def test_win_expectancy_makes_sense(con):
    """Equal teams start even, a lead never hurts, and a hitters' park makes a lead less safe."""
    start = """
        select max(abs(home_win_expectancy - 0.5)) from analytics.win_expectancy
        where inning = 1 and not is_bottom and home_score_difference = 0 and outs = 0
            and bases = '___'
    """
    assert con.execute(start).fetchone()[0] < 1e-9
    falls = """
        select count(*) from (
            select home_win_expectancy - lag(home_win_expectancy) over (
                partition by season, home_team_id, inning, is_bottom, outs, bases
                order by home_score_difference
            ) as gain
            from analytics.win_expectancy
        ) where gain < -1e-9
    """
    assert con.execute(falls).fetchone() == (0,)
    lead = """
        select home_team_id, home_win_expectancy from analytics.win_expectancy
        where season = $1 and inning = 7 and not is_bottom and home_score_difference = 2
            and outs = 0 and bases = '___' and home_team_id in ('COL', 'SEA')
    """
    safe = dict(con.execute(lead, [SEASON]).fetchall())
    assert safe["COL"] < safe["SEA"]


CALCULATED = (*PUBLISHED_BATTING, *PUBLISHED_PITCHING, "wpa", "pitcher_wpa")


@pytest.mark.parametrize("by_team", [False, True])
def test_dates_covering_the_season_equal_the_season_line(con, by_team):
    start, end = metrics.season_dates(con, SEASON)
    season, dates = (
        {
            (row["player_id"], row["team_id"]): [row[stat] for stat in CALCULATED]
            for row in rows
            if any(row[stat] is not None for stat in CALCULATED)
        }
        for rows in (
            metrics.advanced_season_lines(con, SEASON, SEASON, by_team=by_team),
            metrics.advanced_lines_by_dates(con, start, end, by_team=by_team),
        )
    )
    assert len(season) > 1400
    assert season == dates


@pytest.mark.parametrize("league", metrics.LEAGUES)
@pytest.mark.parametrize("stat", metrics.ADVANCED_LEADER_STATS)
def test_leaders_agree_with_the_lines_and_with_the_full_date_range(con, stat, league):
    start, end = metrics.season_dates(con, SEASON)
    season = metrics.advanced_leaders(con, SEASON, stat, league=league)
    dates = metrics.advanced_leaders_by_dates(con, start, end, stat, league=league)
    assert len(season) >= 10
    pick = [(row["rank"], row["player_id"], row["value"]) for row in season]
    assert pick == [(row["rank"], row["player_id"], row["value"]) for row in dates]
    if league == "MLB":
        lines = {
            line["player_id"]: line[stat]
            for line in metrics.advanced_season_lines(con, SEASON, SEASON)
        }
        assert all(lines[player] == value for _, player, value in pick)
