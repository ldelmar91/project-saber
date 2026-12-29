"""Tests for the WAR models, using tiny hand-made rows. test_data_fangraphs.py checks the results
against FanGraphs."""

import pytest

from saber.config import SQL_DIR
from saber.db import connect, create_raw_tables
from saber.transform import run_transforms

SEASON = {"season": 2025}
GAME = SEASON | {"game_id": "AAA202505010", "game_date": "2025-05-01"}
RAW_PLAY = {"season": 2025, "event": "K", "top_bot": 0, "batteam": "BBB", "pitteam": "AAA"}
RAW_PLAY |= {"batter": "batta001", "pitcher": "pitca001", "gametype": "regular"}
RAW_PLAY |= {"date": "2025-05-01", "inning": 1, "score_v": 0, "score_h": 0, "outs_pre": 0}
RAW_PLAY |= {"outs_post": 0, "runs": 0, "pn": 1}


@pytest.fixture
def con():
    """Every table, empty, with its real columns."""
    with connect(":memory:") as connection:
        create_raw_tables(connection)
        run_transforms(connection)
        yield connection


def insert(con, table, *rows):
    for row in rows:
        names = ", ".join(f'"{name}"' for name in row)
        marks = ", ".join("?" for _ in row)
        con.execute(f"insert into {table} ({names}) values ({marks})", list(row.values()))


def run_model(con, name):
    con.execute((SQL_DIR / "analytics" / f"{name}.sql").read_text(encoding="utf-8"))


def test_an_older_database_gets_the_new_columns():
    with connect(":memory:") as con:
        con.execute("create schema raw")
        con.execute(
            "create table raw.fangraphs_park_factors "
            '(season integer, Team varchar, "Basic (5yr)" double)'
        )
        con.execute("insert into raw.fangraphs_park_factors values (2025, 'Reds', 104)")
        create_raw_tables(con)
        create_raw_tables(con)
        rows = con.execute('select Team, "Basic (5yr)", FIP from raw.fangraphs_park_factors')
        assert rows.fetchall() == [("Reds", 104, None)]


@pytest.mark.parametrize(
    ("after", "result"),
    [
        ({"run1": "runna001"}, "scored"),
        ({"brout1": 5}, "out"),
        ({"br3_post": "runna001"}, "third"),
        ({"br2_post": "runna001"}, "second"),
        ({"outs_post": 3}, None),  # another runner's out ended the inning
    ],
)
def test_what_became_of_a_runner(con, after, result):
    insert(con, "raw.retrosheet_plays", RAW_PLAY | {"gid": "G", "br1_pre": "runna001"} | after)
    run_transforms(con)
    query = "select first_result, second_result from staging.retrosheet_plays"
    assert con.execute(query).fetchall() == [(result, None)]


def test_leverage_is_one_on_average_and_grows_late_in_a_close_game(con):
    """An inning gives 0 or 1 run, equally likely, or 1 for certain with a man on second."""
    team = {"season": 2025, "teamID": "AAL", "teamIDretro": "AAA", "lgID": "AL", "franchID": "AAA"}
    insert(con, "raw.lahman_teams", team | {"name": "Testers"})
    factor = {"season": 2025, "Team": "Testers", "Basic (5yr)": 100}
    insert(con, "raw.fangraphs_park_factors", factor)
    play = RAW_PLAY | {"pa": 1, "outs_post": 3}
    insert(con, "raw.retrosheet_plays", play | {"gid": "G0", "runs": 0})
    insert(con, "raw.retrosheet_plays", play | {"gid": "G1", "runs": 1})
    insert(con, "raw.retrosheet_plays", play | {"gid": "G2", "runs": 1, "br2_pre": "x"})
    run_transforms(con)
    rows = con.execute(
        "select inning, is_bottom, home_score_difference, bases, leverage_index "
        "from analytics.leverage_index"
    ).fetchall()
    leverage = {row[:4]: row[4] for row in rows}
    first = leverage[1, False, 0, "___"]
    certain = leverage[1, False, 0, "_2_"]
    assert certain == pytest.approx(0)  # the run was certain, so it changes nothing
    assert (2 * first + certain) / 3 == pytest.approx(1)
    assert leverage[9, True, 0, "___"] > first > leverage[1, False, 10, "___"]
    assert (9, True, 1, "___") not in leverage  # the home team has already won


def test_framing_credits_the_catcher_who_gets_more_strikes(con):
    """Eight pitches in one spot, half called strikes: three for one catcher, one for the other."""
    pitch = GAME | {"at_bat_number": 1, "pitcher_id": "pitca001", "batter_side": "R"}
    pitch |= {"balls_before": 0, "strikes_before": 0, "plate_x_feet": 0.8, "plate_z_feet": 2.5}
    pitch |= {"strike_zone_top_feet": 3.5, "strike_zone_bottom_feet": 1.5}
    for game, catcher, strikes in (("G1", "catca001", 3), ("G2", "catcb001", 1)):
        insert(
            con,
            "staging.retrosheet_plays",
            SEASON | {"game_id": game, "play_number": 7, "catcher_id": catcher},
        )
        for number in range(1, 5):
            called = "called_strike" if number <= strikes else "ball"
            last = {"play_number": 7} if number == 4 else {}  # only on the last pitch
            row = pitch | {"game_id": game, "pitch_number": number, "pitch_description": called}
            insert(con, "analytics.fct_pitches", row | last)
    run_model(con, "26_fct_framing_game")
    rows = con.execute(
        "select catcher_id, called_pitches, extra_strikes, framing_runs "
        "from analytics.fct_framing_game order by catcher_id"
    ).fetchall()
    runs = 0.125 * 4 / (4 + 1500)
    assert rows[0][:2] == ("catca001", 4) and rows[1][:2] == ("catcb001", 4)
    assert rows[0][2:] == pytest.approx((1, runs))
    assert rows[1][2:] == pytest.approx((-1, -runs))


PITCHED = GAME | {"team_id": "AAA", "games_started": 1, "outs_pitched": 18, "runs_allowed": 3}
PITCHED |= {"home_runs_allowed": 1, "walks_allowed": 2, "hit_batters": 0, "pitcher_strikeouts": 6}


def pitcher_wars(con, *lines, framing=None):
    """Build pitcher WAR for one team, and return it by player."""
    insert(con, "analytics.dim_teams", SEASON | {"team_id": "AAA", "league": "AL"})
    factors = {"team_id": "AAA", "park_factor": 1.0, "fip_park_factor": 1.0}
    insert(con, "analytics.park_factors", SEASON | factors)
    for player, line in lines:
        insert(con, "analytics.fct_pitching_game", PITCHED | {"player_id": player} | line)
    for player, runs in (framing or {"nobody": 0}).items():
        row = {"game_id": GAME["game_id"], "pitcher_id": player, "framing_runs": runs}
        insert(con, "analytics.fct_framing_game", SEASON | row)
    run_model(con, "27_fct_pitcher_war_game")
    return dict(
        con.execute("select player_id, pitcher_war from analytics.fct_pitcher_war_game").fetchall()
    )


def test_pitcher_war_adds_up_to_the_league_total(con):
    wars = pitcher_wars(con, ("a", {}), ("b", {}))
    assert wars == pytest.approx({"a": 430 / 2430 / 2, "b": 430 / 2430 / 2})


def test_pitcher_war_rewards_fip_and_takes_away_framing(con):
    lines = [("a", {}), ("b", {"pitcher_strikeouts": 9}), ("c", {}), ("d", {"runs_allowed": 0})]
    wars = pitcher_wars(con, *lines, framing={"c": 1.0})
    assert wars["b"] > wars["a"] > wars["c"]
    assert wars["d"] == pytest.approx(wars["a"])  # runs allowed don't count, only FIP


def test_pitcher_war_gives_a_starter_more_than_a_reliever_for_the_same_line(con):
    wars = pitcher_wars(con, ("a", {}), ("b", {"games_started": 0}))
    # Both are average, so only the replacement level differs: 0.12 against 0.03 per nine innings.
    assert wars["a"] - wars["b"] == pytest.approx(0.09 * 6 / 9)


def test_pitcher_war_has_no_rows_without_pitches(con):
    insert(con, "analytics.dim_teams", SEASON | {"team_id": "AAA", "league": "AL"})
    factors = {"team_id": "AAA", "park_factor": 1.0, "fip_park_factor": 1.0}
    insert(con, "analytics.park_factors", SEASON | factors)
    insert(con, "analytics.fct_pitching_game", PITCHED | {"player_id": "a"})
    run_model(con, "27_fct_pitcher_war_game")
    assert con.execute("select * from analytics.fct_pitcher_war_game").fetchall() == []


def test_runner_advances_compare_with_the_average_runner(con):
    """From first on a single, one runner scores and one stops at third, worth half a run."""
    for number, (bases, runs) in enumerate([({}, 0), ({"br3_pre": "x"}, 1), ({"br3_pre": "x"}, 0)]):
        play = RAW_PLAY | {"gid": f"E{number}", "outs_post": 3, "runs": runs}
        insert(con, "raw.retrosheet_plays", play | bases)
    single = RAW_PLAY | {"pa": 1, "single": 1, "double": 0, "triple": 0, "hr": 0, "firstf": 8}
    scores = {"gid": "S1", "br1_pre": "runna001", "run1": "runna001", "runs": 1}
    stops = {"gid": "S2", "br1_pre": "runnb001", "br3_post": "runnb001"}
    insert(con, "raw.retrosheet_plays", single | scores)
    insert(con, "raw.retrosheet_plays", single | stops)
    run_transforms(con)
    rows = con.execute(
        "select runner_id, result, advance_runs from analytics.fct_runner_advances "
        "order by runner_id"
    ).fetchall()
    assert [row[:2] for row in rows] == [("runna001", "scored"), ("runnb001", "third")]
    assert [row[2] for row in rows] == pytest.approx([0.73 * 0.25, -0.73 * 0.25])


def test_batter_war_adds_up_and_credits_hard_positions(con):
    """Two hitters with the same line. One caught nine innings, the other batted as the DH."""
    insert(con, "analytics.dim_teams", SEASON | {"team_id": "AAA", "league": "AL"})
    insert(con, "analytics.park_factors", SEASON | {"team_id": "AAA", "park_factor": 1.0})
    insert(con, "analytics.league_baselines", SEASON | {"league": "AL"})
    con.execute("update analytics.league_baselines set wrc_per_plate_appearance = 0.12")
    weights = ("walk", "hit_by_pitch", "single", "double", "triple", "home_run")
    constants = SEASON | {f"{name}_weight": 1.0 for name in weights}
    constants |= {"league_woba": 0.3, "woba_scale": 1.25, "runs_per_plate_appearance": 0.12}
    constants |= {"runs_per_win": 10, "stolen_base_runs": 0.2, "caught_stealing_runs": -0.4}
    insert(con, "analytics.season_constants", constants)
    names = ("walks", "intentional_walks", "hit_by_pitch", "doubles", "triples", "home_runs")
    blank = GAME | {name: 0 for name in names} | {"singles": 0, "sacrifice_flies": 0}
    blank |= {"plate_appearances": 0, "at_bats": 0, "outs_before": 0, "outs_after": 0}
    hit = {"batting_team_id": "AAA", "plate_appearances": 1, "at_bats": 1, "singles": 1}
    for number, (player, position) in enumerate([("catca001", 2), ("hitta001", 10)]):
        play = {"play_number": number, "batter_id": player, "batter_position": position}
        insert(con, "staging.retrosheet_plays", blank | hit | play)
        steals = {"stolen_bases": int(position == 10), "caught_stealing": 0}
        line = {"team_id": "AAA", "player_id": player}
        insert(con, "analytics.fct_batting_game", GAME | line | steals)
    caught = GAME | {"team_id": "AAA", "player_id": "catca001", "position": 2, "outs_played": 27}
    insert(con, "analytics.fct_fielding_runs_game", caught | {"fielding_runs": 0.4})
    framed = {"game_id": GAME["game_id"], "catcher_id": "catca001", "framing_runs": 0.3}
    insert(con, "analytics.fct_framing_game", SEASON | framed)
    insert(con, "staging.savant_fielding", SEASON | {"mlb_id": 1, "position": 2})
    insert(con, "analytics.dim_players", {"player_id": "hitta001", "mlb_id": 5})
    insert(con, "staging.savant_baserunning", SEASON | {"mlb_id": 5, "extra_base_runs": 0.6})
    run_model(con, "30_fct_batter_war_game")
    cursor = con.execute("select * from analytics.fct_batter_war_game order by player_id")
    names = [column[0] for column in cursor.description]
    catcher, hitter = (dict(zip(names, row, strict=True)) for row in cursor.fetchall())

    assert catcher["batting_runs"] == pytest.approx((1 - 0.3) / 1.25)
    assert catcher["position_runs"] == pytest.approx(12.5 / 162)
    assert hitter["position_runs"] == pytest.approx(-17.5 / 162 / 4.2)
    assert (catcher["fielding_runs"], catcher["framing_runs"]) == (0.4, 0.3)
    assert (hitter["fielding_runs"], hitter["framing_runs"]) == (0, 0)
    assert (catcher["advance_runs"], hitter["advance_runs"]) == (0, 0.6)
    # One steal in two times on first, so an average player had half a steal.
    assert (catcher["steal_runs"], hitter["steal_runs"]) == pytest.approx((-0.1, 0.1))
    parts = [name for name in names if name.endswith("_runs")]
    above_average = sum(p[n] for p in (catcher, hitter) for n in parts if n != "replacement_runs")
    assert above_average == pytest.approx(0)
    for player in (catcher, hitter):
        assert player["batter_war"] == pytest.approx(sum(player[n] for n in parts) / 10)
    assert catcher["batter_war"] + hitter["batter_war"] == pytest.approx(570 / 2430)


def test_batter_war_has_no_rows_without_fielding(con):
    insert(con, "analytics.fct_batting_game", GAME | {"team_id": "AAA", "player_id": "a"})
    run_model(con, "30_fct_batter_war_game")
    assert con.execute("select * from analytics.fct_batter_war_game").fetchall() == []


def test_fielding_runs_split_a_doubleheader_and_average_zero_at_each_position(con):
    """One shortstop plays 27 and 9 outs in two games on a day, another plays 36 for the rivals."""
    for number, name in ((1, "shora001"), (2, "shorb001")):
        insert(con, "analytics.dim_players", {"player_id": name, "mlb_id": number})
    for game, team, player, outs in (
        ("G1", "AAA", "shora001", 27),
        ("G2", "AAA", "shora001", 9),
        ("G1", "BBB", "shorb001", 36),
    ):
        # Regression: a play from a suspended game's second day still belongs to its first.
        play = GAME | {"game_id": game, "fielding_team_id": team, "shortstop_id": player}
        play |= {"game_date": "2025-05-02"} if game == "G2" else {}
        insert(con, "staging.retrosheet_plays", play | {"outs_before": 0, "outs_after": outs})
    insert(con, "staging.retrosheet_games", GAME | {"game_id": "G1"}, GAME | {"game_id": "G2"})
    day = SEASON | {"game_date": GAME["game_date"], "position": 6, "outs_played": 36}
    day |= {"arm_runs": 0.4, "throwing_runs": 0, "blocking_runs": 0}
    insert(con, "staging.savant_fielding", day | {"mlb_id": 1, "range_runs": 1.6})
    insert(con, "staging.savant_fielding", day | {"mlb_id": 2, "range_runs": 0.6})
    run_model(con, "29_fct_fielding_runs_game")
    rows = con.execute(
        "select game_id, player_id, range_runs, fielding_runs "
        "from analytics.fct_fielding_runs_game order by player_id, game_id"
    ).fetchall()
    assert [row[:2] for row in rows] == [
        ("G1", "shora001"), ("G2", "shora001"), ("G1", "shorb001")
    ]  # fmt: skip
    # Three runs in 72 outs is the average, so 1.5 comes off each player's day.
    assert [row[2] for row in rows] == pytest.approx([1.2, 0.4, 0.6])
    assert [row[3] for row in rows] == pytest.approx([0.375, 0.125, -0.5])
