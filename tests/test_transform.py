"""Tests for the staging and analytics models, using tiny hand-made raw rows."""

import duckdb
import pytest

from saber import cli
from saber.db import connect, create_raw_tables
from saber.transform import run_transforms

LINE = {"season": 2025, "gid": "AAA202505010", "team": "AAA", "stattype": "value"}
LINE |= {"gametype": "regular", "date": "2025-05-01", "vishome": "h"}
BATTER = LINE | {"id": "testa001"}
PITCHER = LINE | {"id": "testp001"}
GAME = {"season": 2025, "gid": "AAA202505010", "visteam": "BBB", "hometeam": "AAA"}
GAME |= {"gametype": "regular", "date": "2025-05-01"}
PLAY = {"season": 2025, "gid": "AAA202505010", "pn": 1, "event": "K", "inning": 1, "top_bot": 0}
PLAY |= {"batteam": "BBB", "pitteam": "AAA", "batter": "testa001", "pitcher": "testp001"}
PLAY |= {"gametype": "regular", "date": "2025-05-01", "score_v": 2, "score_h": 5}
SEASON_LINE = {"season": 2025, "playerID": "testa01", "stint": 1, "teamID": "AAL", "lgID": "AL"}
TEAM = {"season": 2025, "teamID": "AAL", "teamIDretro": "AAA", "lgID": "AL", "divID": "E"}
TEAM |= {"franchID": "AAA", "name": "Testers"}


@pytest.fixture
def con():
    with connect(":memory:") as connection:
        create_raw_tables(connection)
        yield connection


def insert(con, table, *rows):
    for row in rows:
        names = ", ".join(f'"{name}"' for name in row)
        marks = ", ".join("?" for _ in row)
        con.execute(f"insert into raw.{table} ({names}) values ({marks})", list(row.values()))


def add_person(con, player_id, retro_id, **facts):
    number = con.execute("select count(*) from raw.lahman_people").fetchone()[0]
    insert(con, "lahman_people", {"ID": number, "playerID": player_id, "retroID": retro_id} | facts)


def fetch(con, query):
    return con.execute(query).fetchall()


def test_every_model_builds_from_empty_raw_tables_and_can_run_again(con):
    counts = run_transforms(con)
    assert len([t for t in counts if t.startswith("staging.")]) == 23
    assert set(counts.values()) == {0}
    assert run_transforms(con) == counts


@pytest.mark.parametrize(
    ("raw", "row", "model"),
    [
        ("retrosheet_batting", BATTER, "retrosheet_batting"),
        ("retrosheet_pitching", PITCHER, "retrosheet_pitching"),
        ("retrosheet_teamstats", LINE, "retrosheet_team_games"),
    ],
)
def test_staging_keeps_one_version_of_regular_season_lines(con, raw, row, model):
    insert(
        con,
        raw,
        row,
        row | {"stattype": "official"},
        row | {"gid": "AAA202510010", "gametype": "wildcard"},
        row | {"gid": "AAA202509290", "gametype": "playoff"},  # a tiebreaker game counts
    )
    run_transforms(con)
    games = fetch(con, f"select game_id from staging.{model} order by 1")
    assert games == [("AAA202505010",), ("AAA202509290",)]


def test_staging_games_keep_doubleheaders_and_drop_the_postseason(con):
    insert(
        con,
        "retrosheet_gameinfo",
        GAME | {"gid": "AAA202505011", "number": 1},
        GAME | {"gid": "AAA202505012", "number": 2},
        GAME | {"gid": "AAA202510010", "gametype": "worldseries"},
    )
    run_transforms(con)
    games = fetch(con, "select game_id, game_number from staging.retrosheet_games order by 1")
    assert games == [("AAA202505011", 1), ("AAA202505012", 2)]


def test_blank_stats_stay_null_but_blank_flags_are_zero(con):
    insert(con, "retrosheet_pitching", PITCHER | {"wp": 1, "p_w": 2, "p_wp": 3})
    insert(con, "retrosheet_batting", BATTER | {"ph": 1})
    run_transforms(con)
    pitching = fetch(
        con,
        "select wins, losses, saves, games_started, games_finished, complete_games, "
        "walks_allowed, wild_pitches, earned_runs from staging.retrosheet_pitching",
    )
    assert pitching == [(1, 0, 0, 0, 0, 0, 2, 3, None)]
    batting = fetch(
        con,
        "select pinch_hit, pinch_ran, played_designated_hitter, hits, lineup_position "
        "from staging.retrosheet_batting",
    )
    assert batting == [(1, 0, 0, None, None)]


def test_players_are_keyed_on_the_retrosheet_id_and_limited_to_loaded_seasons(con):
    add_person(con, "testa01", "testa001", nameFirst="Sam", nameLast="Testa", birthYear=1999)
    add_person(con, "testa02", "testa002", nameFirst="Sam", nameLast="Testa")  # same name
    add_person(con, "oldie01", "testa001")  # shares an ID, but is in no loaded season
    person = {"key_person": "a", "key_uuid": "a", "key_retro": "testa001"}
    insert(con, "chadwick_people", person | {"key_mlbam": 12, "key_fangraphs": "sa34"})
    insert(con, "chadwick_people", {"key_person": "b", "key_uuid": "b"})  # no Retrosheet ID
    insert(con, "lahman_batting", SEASON_LINE)
    insert(con, "lahman_pitching", SEASON_LINE)  # also pitched: still one player
    insert(con, "lahman_fielding", SEASON_LINE | {"playerID": "testa02", "POS": "SS"})
    run_transforms(con)
    players = fetch(
        con,
        "select player_id, lahman_player_id, mlb_id, fangraphs_id, player_name, birth_date "
        "from analytics.dim_players order by 1",
    )
    assert players == [
        ("testa001", "testa01", 12, "sa34", "Sam Testa", None),
        ("testa002", "testa02", None, None, "Sam Testa", None),
    ]
    assert fetch(con, "select count(*) from staging.chadwick_people") == [(1,)]


def test_season_lines_use_the_shared_player_and_team_ids(con):
    """Lahman's IDs are translated, stints stay apart, and each season finds its own team row."""
    add_person(con, "testa01", "testa001")
    insert(con, "lahman_teams", TEAM, TEAM | {"season": 2024, "teamIDretro": "OLD"})
    insert(con, "lahman_teams", TEAM | {"teamID": "BBB", "teamIDretro": "BBB"})
    both = [SEASON_LINE, SEASON_LINE | {"stint": 2, "teamID": "BBB"}]
    insert(con, "lahman_batting", *both, SEASON_LINE | {"season": 2024})
    insert(con, "lahman_pitching", *both)
    insert(con, "lahman_fielding", *(row | {"POS": "P"} for row in both))
    run_transforms(con)
    keys = "select season, player_id, stint, team_id from analytics.fct_{}_season order by all"
    expected = [(2025, "testa001", 1, "AAA"), (2025, "testa001", 2, "BBB")]
    assert fetch(con, keys.format("batting")) == [(2024, "testa001", 1, "OLD"), *expected]
    assert fetch(con, keys.format("pitching")) == expected
    assert fetch(con, keys.format("fielding")) == expected


def test_season_plate_appearances_add_five_stats_and_stay_null_when_one_is_blank(con):
    stats = {"AB": 100, "BB": 20, "HBP": 3, "SH": 2, "SF": 1}
    insert(con, "lahman_batting", SEASON_LINE | stats)
    insert(con, "lahman_batting", SEASON_LINE | stats | {"stint": 2, "SF": None})
    run_transforms(con)
    query = "select plate_appearances from analytics.fct_batting_season order by stint"
    assert fetch(con, query) == [(126,), (None,)]


def test_team_names_codes_and_results(con):
    insert(con, "lahman_teams", TEAM | {"DivWin": "Y", "WSWin": "N", "W": 90, "ER": 600})
    run_transforms(con)
    team = fetch(
        con, "select team_id, lahman_team_id, team_name, division from analytics.dim_teams"
    )
    assert team == [("AAA", "AAL", "Testers", "East")]
    season = fetch(
        con,
        "select team_id, won_division, won_world_series, won_league, wins, pitcher_earned_runs "
        "from analytics.fct_team_season",
    )
    assert season == [("AAA", True, False, None, 90, 600)]


def test_traded_player_keeps_both_lines_in_one_game(con):
    insert(con, "retrosheet_batting", BATTER, BATTER | {"team": "BBB", "vishome": "v"})
    run_transforms(con)
    rows = fetch(con, "select team_id, is_home from analytics.fct_batting_game order by 1")
    assert rows == [("AAA", True), ("BBB", False)]


def test_game_scores_go_to_the_right_team(con):
    score = {"hruns": 5, "vruns": 2, "wteam": "AAA", "lteam": "BBB", "suspend": "2025-06-07"}
    insert(con, "retrosheet_gameinfo", GAME | score)
    run_transforms(con)
    rows = fetch(
        con,
        "select home_team_id, home_score, away_team_id, away_score, winning_team_id, "
        "game_date::varchar, completed_date::varchar from analytics.fct_games",
    )
    assert rows == [("AAA", 5, "BBB", 2, "AAA", "2025-05-01", "2025-06-07")]


def test_fangraphs_war_uses_the_shared_player_id(con):
    """In staging, a player who never batted has no wOBA; FanGraphs' 0 would look real."""
    add_person(con, "testa01", "testa001")
    person = {"key_person": "a", "key_uuid": "a", "key_retro": "testa001"}
    insert(con, "chadwick_people", person | {"key_fangraphs": "34"})
    insert(con, "lahman_batting", SEASON_LINE)
    line = {"season": 2025, "playerid": "34", "WAR": 1.5}
    insert(con, "fangraphs_batting", line | {"PA": 0, "wOBA": 0})
    insert(con, "fangraphs_batting", line | {"season": 2024, "PA": 4, "wOBA": 0, "wRC+": -100})
    insert(con, "fangraphs_pitching", line | {"FIP": 3.25})
    run_transforms(con)
    batting = "select * from analytics.fct_advanced_batting_season order by season"
    assert fetch(con, batting) == [
        (2024, "testa001", 1.5),
        (2025, "testa001", 1.5),
    ]
    published = "select season, woba, wrc_plus from staging.fangraphs_batting order by season"
    assert fetch(con, published) == [
        (2024, 0, -100),  # batted and never reached base: a real 0
        (2025, None, None),
    ]
    pitching = fetch(con, "select * from analytics.fct_advanced_pitching_season")
    assert pitching == [(2025, "testa001", 1.5)]


CONSTANTS = {"season": 2025, "wOBA": 0.3, "wOBAScale": 1.25, "R/PA": 0.12, "cFIP": 3.1}
CONSTANTS |= {"R/W": 9.5, "runSB": 0.2, "runCS": -0.4}
CONSTANTS |= {"wBB": 0.7, "wHBP": 0.72, "w1B": 0.9, "w2B": 1.25, "w3B": 1.6, "wHR": 2.0}


def test_season_constants_have_readable_names(con):
    insert(con, "fangraphs_constants", CONSTANTS)
    run_transforms(con)
    cursor = con.execute("select * from analytics.season_constants")
    row = dict(zip([column[0] for column in cursor.description], cursor.fetchone(), strict=True))
    assert row == {
        "season": 2025,
        "league_woba": 0.3,
        "woba_scale": 1.25,
        "runs_per_plate_appearance": 0.12,
        "fip_constant": 3.1,
        "walk_weight": 0.7,
        "hit_by_pitch_weight": 0.72,
        "single_weight": 0.9,
        "double_weight": 1.25,
        "triple_weight": 1.6,
        "home_run_weight": 2.0,
        "runs_per_win": 9.5,
        "stolen_base_runs": 0.2,
        "caught_stealing_runs": -0.4,
    }


def test_park_factors_find_the_team_by_nickname_within_its_season(con):
    red = TEAM | {"teamID": "RED", "teamIDretro": "RED", "name": "Boston Red Sox"}
    white = TEAM | {"teamID": "WHI", "teamIDretro": "WHI", "name": "Chicago White Sox"}
    angels = TEAM | {"teamID": "LAA", "teamIDretro": "ANA"}
    angels |= {"name": "Los Angeles Angels of Anaheim"}
    insert(con, "lahman_teams", red, white, angels, red | {"season": 2024, "teamIDretro": "OLD"})
    for team, factor in (("Red Sox", 104), ("White Sox", 98), ("Angels", 100), ("Expos", 90)):
        row = {"season": 2025, "Team": team, "Basic (5yr)": factor}
        insert(con, "fangraphs_park_factors", row)
    run_transforms(con)
    # An unknown team keeps its row, so the data test can catch it.
    query = "select team_id, park_factor from analytics.park_factors order by park_factor"
    assert fetch(con, query) == [(None, 0.9), ("WHI", 0.98), ("ANA", 1.0), ("RED", 1.04)]


def test_league_baselines_compare_each_league_with_the_season(con):
    """AAA (AL): a walk, an intentional walk and an out. BBB (NL): a homer and an out."""
    insert(con, "fangraphs_constants", CONSTANTS)
    insert(con, "lahman_teams", TEAM)
    national = {"teamID": "BBL", "teamIDretro": "BBB", "lgID": "NL"}
    insert(con, "lahman_teams", TEAM | national)
    play = PLAY | {"pa": 1, "ab": 0, "single": 0, "double": 0, "triple": 0, "hr": 0}
    play |= {"walk": 0, "iw": 0, "hbp": 0, "sf": 0}
    lines = [
        ("AAA", {"walk": 1}),
        ("AAA", {"walk": 1, "iw": 1}),
        ("AAA", {"ab": 1}),
        ("BBB", {"ab": 1, "hr": 1}),
        ("BBB", {"ab": 1}),
    ]
    for number, (team, result) in enumerate(lines, start=1):
        insert(con, "retrosheet_plays", play | {"pn": number, "batteam": team} | result)
    run_transforms(con)
    rows = fetch(con, "select * from analytics.league_baselines order by league")
    assert [row[:2] for row in rows] == [(2025, "AL"), (2025, "NL")]
    # wOBA .350 (0.7 / 2; the intentional walk doesn't count) and 1.000 (2.0 / 2).
    assert [row[2] for row in rows] == pytest.approx([0.05 / 1.25 + 0.12, 0.7 / 1.25 + 0.12])


def half_innings(con, bases, runs, season=2025):
    """One-play half-innings in inning 1, one for each number of runs, starting with `bases`."""
    for number, scored in enumerate(runs):
        gid = f"CCC{season}{'05' if bases else '04'}{number:02}0"
        play = PLAY | {"season": season, "gid": gid, "score_v": 0, "runs": scored}
        insert(
            con, "retrosheet_plays", play | {"score_h": 0, "outs_pre": 0, "outs_post": 3} | bases
        )


def add_run_chances(con, *, park=100, season=2025):
    """A made-up league: an inning gives 0 or 1 run, equally likely, or 1 from a man on second."""
    team = TEAM | {"season": season}
    insert(con, "lahman_teams", team)
    factor = {"season": season, "Team": "Testers", "Basic (5yr)": park}
    insert(con, "fangraphs_park_factors", factor)
    half_innings(con, {}, [0, 1], season)
    half_innings(con, {"br2_pre": "x"}, [1], season)


def chances(con, inning, is_bottom, bases="___"):
    """Home win expectancy by home score difference, with nobody out."""
    rows = con.execute(
        "select home_score_difference, home_win_expectancy from analytics.win_expectancy "
        "where inning = ? and is_bottom = ? and bases = ? and outs = 0",
        [inning, is_bottom, bases],
    ).fetchall()
    return dict(rows)


def test_win_expectancy_works_back_from_the_end_of_the_game(con):
    add_run_chances(con)
    run_transforms(con)
    ninth = chances(con, 9, True)
    # Tied, a run wins and no run means extra innings. A run behind, a run only ties.
    assert [ninth[d] for d in (-2, -1, 0, 1)] == pytest.approx([0, 0.25, 0.75, 1])
    for inning in range(1, 10):  # two equal teams, before either has batted in the inning
        assert chances(con, inning, False)[0] == pytest.approx(0.5)
    # Two behind with two turns left: a run, none for the visitors, a run, then even in extras.
    assert chances(con, 8, True)[-2] == pytest.approx(0.5 * 0.5 * 0.5 * 0.5)
    assert (min(ninth), max(ninth)) == (-10, 10)


@pytest.mark.parametrize(("season", "tied"), [(2025, 1.0), (2019, 0.75)])
def test_extra_innings_start_with_a_runner_on_second_from_2020(con, season, tied):
    add_run_chances(con, season=season)
    run_transforms(con)
    assert chances(con, 10, True, "_2_")[0] == 1.0
    assert chances(con, 10, True)[0] == pytest.approx(0.75)
    # The visitors failing to score hands over to a bottom half that starts by that year's rule.
    # A run from second is certain, so in 2025 the home team would then win.
    assert chances(con, 10, False)[0] == pytest.approx(
        0.5 * tied + 0.5 * (0.5 if tied == 1 else 0.25)
    )


def test_win_expectancy_scales_run_chances_to_the_home_park(con):
    """A factor of 110 is already halved, so runs there are up by about 20%."""
    add_run_chances(con, park=110)
    run_transforms(con)
    odds = 1.2 ** (0.5 / 0.25)  # exp(ln(1.2) * mean / variance)
    run = odds / (1 + odds)
    assert run / 0.5 == pytest.approx(1.2, abs=0.03)
    assert chances(con, 9, True)[0] == pytest.approx(run + (1 - run) * 0.5)


def test_wpa_is_the_change_in_the_batting_teams_chance(con):
    add_run_chances(con)
    ninth = PLAY | {"inning": 9, "score_v": 0, "score_h": 0, "pa": 1, "outs_pre": 0}
    insert(con, "retrosheet_plays", ninth | {"runs": 0, "outs_post": 3})
    walk_off = {"pn": 2, "top_bot": 1, "batteam": "AAA", "pitteam": "BBB", "runs": 1}
    insert(con, "retrosheet_plays", ninth | walk_off | {"outs_post": 0})
    run_transforms(con)
    rows = fetch(
        con,
        "select home_win_expectancy_before, home_win_expectancy_after, win_probability_added "
        "from analytics.fct_play_wpa where game_id = 'AAA202505010' order by play_number",
    )
    assert rows[0] == pytest.approx((0.5, 0.75, -0.25))  # the visitors lost a quarter
    assert rows[1] == pytest.approx((0.75, 1, 0.25))


def test_wpa_is_null_without_park_factors(con):
    insert(con, "retrosheet_plays", PLAY | {"outs_pre": 0, "outs_post": 1, "runs": 0})
    run_transforms(con)
    query = "select credited_player_id, home_win_expectancy_before from analytics.fct_play_wpa"
    assert fetch(con, query) == [("testa001", None)]
    assert fetch(con, "select count(*) from analytics.win_expectancy") == [(0,)]


@pytest.mark.parametrize(
    ("result", "credited"),
    [
        ({"pa": 1, "sb2": 1}, "testa001"),  # a strikeout with a steal is the batter's play
        ({"sb2": 1}, "first"),
        ({"cs2": 1}, "first"),
        ({"pko3": 1}, "third"),
        ({"sb2": 1, "sb3": 1}, "second"),  # a double steal: the runner furthest along who ran
        ({"wp": 1}, "third"),
        ({"wp": 1, "br1_pre": None, "br2_pre": None, "br3_pre": None}, "testa001"),
    ],
)
def test_wpa_credits_the_runner_on_plays_without_a_plate_appearance(con, result, credited):
    runners = {"br1_pre": "first", "br2_pre": "second", "br3_pre": "third"}
    insert(con, "retrosheet_plays", PLAY | {"pa": 0} | runners | result)
    run_transforms(con)
    assert fetch(con, "select credited_player_id from analytics.fct_play_wpa") == [(credited,)]


def test_fangraphs_innings_become_outs(con):
    for number, innings in enumerate(["0.1", "6.0", "6.2", "200.1"]):
        insert(con, "fangraphs_pitching", {"season": 2025, "playerid": number, "IP": innings})
    run_transforms(con)
    outs = fetch(con, "select outs_pitched from staging.fangraphs_pitching order by fangraphs_id")
    assert outs == [(1,), (18,), (20,), (601,)]


def test_plays_drop_no_play_rows_and_the_postseason(con):
    insert(con, "retrosheet_plays", PLAY, PLAY | {"pn": 2, "event": "NP"}, PLAY | {"pn": 3})
    insert(con, "retrosheet_plays", PLAY | {"gid": "AAA202510010", "gametype": "lcs"})
    run_transforms(con)
    plays = fetch(con, "select game_id, play_number from analytics.fct_plays order by all")
    assert plays == [("AAA202505010", 1), ("AAA202505010", 3)]


def test_play_situation(con):
    """Bases, and the score from the batting team's side in each half of the inning."""
    insert(con, "retrosheet_plays", PLAY | {"br1_pre": "x", "br3_pre": "y", "br2_post": "x"})
    insert(con, "retrosheet_plays", PLAY | {"pn": 2, "top_bot": 1, "br1_pre": "x"})
    run_transforms(con)
    query = """
        select is_bottom, batting_team_score_before, fielding_team_score_before, bases_before,
            bases_after, has_runner_in_scoring_position
        from analytics.fct_plays order by play_number
    """
    assert fetch(con, query) == [
        (False, 2, 5, "1_3", "_2_", True),
        (True, 5, 2, "1__", "___", False),
    ]


def test_switch_hitters_bat_opposite_the_pitcher(con):
    hands = [("B", "R"), ("B", "L"), ("R", "R"), ("L", "L"), ("B", None)]
    for number, (bats, throws) in enumerate(hands):
        insert(con, "retrosheet_plays", PLAY | {"pn": number, "bathand": bats, "pithand": throws})
    run_transforms(con)
    sides = fetch(con, "select batter_side from analytics.fct_plays order by play_number")
    assert sides == [("L",), ("R",), ("R",), ("L",), (None,)]


def test_play_hits_and_batted_ball_types(con):
    out = {"single": 0, "double": 0, "triple": 0, "hr": 0}
    insert(con, "retrosheet_plays", PLAY | out | {"triple": 1, "hittype": "L", "bunt": 0})
    insert(con, "retrosheet_plays", PLAY | out | {"pn": 2, "hittype": "BP", "bunt": 1})
    insert(con, "retrosheet_plays", PLAY | {"pn": 3})  # blank is unknown, not zero
    run_transforms(con)
    query = "select hits, batted_ball_type, is_bunt from analytics.fct_plays order by play_number"
    assert fetch(con, query) == [(1, "line_drive", False), (0, "popup", True), (None, None, None)]


def test_coverage_counts_unmatched_players_and_missing_records(con):
    add_person(con, "testa01", "testa001")
    add_person(con, "noretro01", None)
    insert(con, "lahman_batting", SEASON_LINE, SEASON_LINE | {"playerID": "noretro01"})
    insert(con, "lahman_fielding", SEASON_LINE | {"POS": "SS"})
    insert(con, "retrosheet_batting", BATTER)
    insert(con, "retrosheet_pitching", PITCHER)  # testp001 is not in Lahman
    insert(con, "fangraphs_batting", {"season": 2025, "playerid": "99"})  # in no register
    insert(con, "retrosheet_gameinfo", GAME | {"box": "y", "pbp": "y"})
    insert(con, "retrosheet_gameinfo", GAME | {"gid": "AAA202505020"})  # blanks count as gaps
    insert(con, "retrosheet_gameinfo", GAME | {"gid": "AAA202405010", "season": 2024})
    run_transforms(con)
    assert fetch(con, "select * from analytics.source_coverage order by season, source") == [
        (2024, "retrosheet", 0, 0, 0, 1, 1, 1, None),
        (2025, "fangraphs", 1, 1, 1, None, None, None, None),
        (2025, "lahman", 3, 2, 1, None, None, None, None),
        (2025, "retrosheet", 2, 2, 1, 2, 1, 1, None),
    ]


def test_a_failed_run_keeps_the_old_tables(con):
    insert(con, "lahman_batting", SEASON_LINE)
    run_transforms(con)
    insert(con, "lahman_batting", SEASON_LINE | {"stint": 2})
    con.execute("drop table raw.chadwick_people")  # fails after staging.lahman_batting is rebuilt
    with pytest.raises(duckdb.CatalogException):
        run_transforms(con)
    assert fetch(con, "select count(*) from staging.lahman_batting") == [(1,)]


def test_cli_transform(tmp_path, monkeypatch, capsys):
    path = tmp_path / "saber.duckdb"
    monkeypatch.setenv("SABER_DB_PATH", str(path))
    assert cli.main(["transform"]) == 1
    assert "Run `saber load` first" in capsys.readouterr().err
    assert not path.exists()

    with connect(path) as con:
        create_raw_tables(con)
        insert(con, "lahman_teams", TEAM)
    assert cli.main(["transform"]) == 0
    assert "analytics.dim_teams  1 rows" in capsys.readouterr().out


def test_every_play_of_a_suspended_game_counts_on_the_day_it_started(con):
    """Regression: plays were dated by the day they happened, so a date range split the game."""
    insert(con, "retrosheet_gameinfo", GAME)
    insert(con, "retrosheet_plays", PLAY, PLAY | {"pn": 2, "date": "2025-05-03"})
    run_transforms(con)
    dates = "select distinct game_date::varchar from analytics.fct_plays"
    assert fetch(con, dates) == [("2025-05-01",)]
