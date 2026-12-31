"""Tests for the approach study's decisions, contact and swing, on made-up pitches."""

import importlib.util
from pathlib import Path

import duckdb
import pytest

STUDY = Path(__file__).resolve().parents[1] / "studies" / "approach"
_spec = importlib.util.spec_from_file_location("approach_score", STUDY / "score.py")
score = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(score)

COLUMNS = {
    "season": "integer",
    "game_id": "varchar",
    "at_bat_number": "integer",
    "pitch_number": "integer",
    "game_date": "date",
    "batter_id": "varchar",
    "batter_side": "varchar",
    "balls_before": "integer",
    "strikes_before": "integer",
    "pitch_type": "varchar",
    "pitch_description": "varchar",
    "is_bunt": "boolean",
    "plate_x_feet": "double",
    "plate_z_feet": "double",
    "strike_zone_top_feet": "double",
    "strike_zone_bottom_feet": "double",
    "bat_speed": "double",
    "swing_length_feet": "double",
    "run_expectancy_change": "double",
}
# A fastball down the middle on 0-0, taken, by a right-handed hitter.
PITCH = {
    "season": 2025,
    "game_id": "G1",
    "at_bat_number": 1,
    "game_date": "2025-05-01",
    "batter_side": "R",
    "balls_before": 0,
    "strikes_before": 0,
    "pitch_type": "FF",
    "pitch_description": "called_strike",
    "is_bunt": None,
    "plate_x_feet": 0.0,
    "plate_z_feet": 2.5,
    "strike_zone_top_feet": 3.5,
    "strike_zone_bottom_feet": 1.5,
    "bat_speed": None,
    "swing_length_feet": None,
    "run_expectancy_change": -0.04,
}


def take(batter, runs=-0.04, **changes):
    return {"batter_id": batter, "run_expectancy_change": runs, **changes}


def swing(batter, result="foul", runs=0.0, speed=70.0, length=7.0, **changes):
    return {
        "batter_id": batter,
        "pitch_description": result,
        "run_expectancy_change": runs,
        "bat_speed": speed,
        "swing_length_feet": length,
        **changes,
    }


# What other hitters do with that fastball. "regular" plays too little to be scored himself.
# Swings: 6 of 10, 2 of them misses. A miss is worth -0.10 runs and contact 0.05, so a miss costs
# 0.15 and the average swing is worth 0. Takes are worth -0.04. Bat speed averages 70, and among
# swings that touch the ball each extra mph is worth 0.01 runs.
LEAGUE = [
    *[take("regular")] * 4,
    *[swing("regular", "swinging_strike", -0.10, 70)] * 2,
    *[swing("regular", "foul", 0.03, 68)] * 2,
    *[swing("regular", "hit_into_play", 0.07, 72)] * 2,
]


# What one plate appearance adds to each column of fct_plays, and what each is worth.
PLAY_COLUMNS = [
    "at_bats",
    "walks",
    "intentional_walks",
    "hit_by_pitch",
    "singles",
    "doubles",
    "triples",
    "home_runs",
    "sacrifice_flies",
]
WEIGHTS = {
    "walk_weight": 0.7,
    "hit_by_pitch_weight": 0.72,
    "single_weight": 0.9,
    "double_weight": 1.25,
    "triple_weight": 1.6,
    "home_run_weight": 2.0,
}


def scores(pitches, half="building", held_back=(), plays=(), opponents=None):
    """game_scores as {(player, game): row}, for hitters whose names start with 'h'."""
    opponents = opponents or {}
    con = duckdb.connect()
    con.execute("attach ':memory:' as warehouse")
    con.execute("create schema warehouse.analytics")
    columns = ", ".join(f"{name} {kind}" for name, kind in COLUMNS.items())
    con.execute(f"create table warehouse.analytics.fct_pitches ({columns})")
    marks = ", ".join("?" * len(COLUMNS))
    for number, pitch in enumerate(pitches):
        row = {**PITCH, "pitch_number": number, **pitch}
        con.execute(
            f"insert into warehouse.analytics.fct_pitches values ({marks})",
            [row[name] for name in COLUMNS],
        )
    counts = ", ".join(f"{name} integer" for name in PLAY_COLUMNS)
    con.execute(
        "create table warehouse.analytics.fct_plays "
        f"(season integer, batter_id varchar, game_id varchar, fielding_team_id varchar, {counts})"
    )
    for batter, game, *events in plays:
        con.execute(
            "insert into warehouse.analytics.fct_plays values (2025, ?, ?, ?"
            + ", ?" * len(PLAY_COLUMNS)
            + ")",
            [
                batter,
                game,
                opponents.get(game, "BOS"),
                *(int(name in events) for name in PLAY_COLUMNS),
            ],
        )
    weights = ", ".join(f"{value} as {name}" for name, value in WEIGHTS.items())
    con.execute(
        f"create table warehouse.analytics.season_constants as select 2025 as season, {weights}"
    )
    con.execute("create table hitters (player_id varchar, half varchar)")
    studied = {p["batter_id"] for p in pitches if p["batter_id"].startswith("h")}
    for player in sorted(studied):
        where = "held_back" if player in held_back else "building"
        con.execute("insert into hitters values (?, ?)", [player, where])
    score.build_scores(con, scored_half=half)
    table = con.execute("select * from game_scores").df()
    rows = {(r["player_id"], r["game_id"]): r for r in table.to_dict("records")}
    return con, rows


def test_decisions_compare_his_choice_with_the_usual_mix():
    # Others swing 60% of the time, so the usual mix is worth 0.6 * 0 + 0.4 * -0.04 = -0.016.
    _, rows = scores([*LEAGUE, take("h1"), take("h1")])
    assert rows["h1", "G1"]["decision_runs"] == pytest.approx(2 * (-0.04 + 0.016))
    assert rows["h1", "G1"]["contact_runs"] == rows["h1", "G1"]["swing_runs"] == 0
    _, rows = scores([*LEAGUE, swing("h1")])
    assert rows["h1", "G1"]["decision_runs"] == pytest.approx(0.016)


def test_contact_is_expected_misses_minus_misses_times_the_cost_of_a_miss():
    miss, touch = swing("h1", "foul_tip"), swing("h1", "foul")
    _, rows = scores([*LEAGUE, touch])
    assert rows["h1", "G1"]["contact_runs"] == pytest.approx((1 / 3) * 0.15)
    _, rows = scores([*LEAGUE, miss])
    assert rows["h1", "G1"]["contact_runs"] == pytest.approx((1 / 3 - 1) * 0.15)


def test_swing_is_extra_bat_speed_times_the_value_of_1_mph():
    # Only the four swings that touched the ball vary in speed, by 2 mph for 0.02 runs.
    _, rows = scores([*LEAGUE, swing("h1", speed=75, length=7.5)])
    row = rows["h1", "G1"]
    assert row["swing_runs"] == pytest.approx(5 * 0.01)
    assert (row["extra_bat_speed"], row["tracked_swings"]) == (pytest.approx(5), 1)
    assert row["extra_swing_length"] == pytest.approx(0.5)


@pytest.mark.parametrize("speed", [None, 49.9])
def test_a_swing_without_a_full_bat_speed_counts_as_average(speed):
    _, rows = scores([*LEAGUE, swing("h1", speed=speed)])
    row = rows["h1", "G1"]
    assert (row["swings"], row["tracked_swings"], row["swing_runs"]) == (1, 0, 0)
    assert row["contact_runs"] == pytest.approx(0.05)


def test_his_own_results_never_change_his_scores():
    def his(runs):
        return [swing("h1", "hit_into_play", runs), swing("h1", "foul", runs, 74), take("h1", runs)]

    _, poor = scores([*LEAGUE, *his(-0.3)])
    _, great = scores([*LEAGUE, *his(1.4)])
    assert great == poor


def test_held_back_hitters_are_left_out_and_set_no_average():
    ours = [*LEAGUE, swing("h1", speed=75), take("h1")]
    theirs = [swing("h9", "swinging_strike", -0.5, 90)] * 5
    _, without = scores(ours)
    con, rows = scores([*ours, *theirs], held_back=["h9"])
    assert rows == without
    assert con.execute("select count(*) from pitches where batter_id = 'h9'").fetchall() == [(0,)]


def test_opening_the_held_back_hitters_scores_only_them():
    theirs = [swing("h9", speed=75), swing("h8", "swinging_strike", -0.5, 90)]
    _, rows = scores([*LEAGUE, *theirs], half="held_back", held_back=["h8", "h9"])
    assert set(rows) == {("h9", "G1"), ("h8", "G1")}
    # h8 is held back too, so his swing doesn't move h9's averages.
    assert rows["h9", "G1"]["swing_runs"] == pytest.approx(0.05)


def test_left_out_pitches():
    kept = [*LEAGUE, take("h1")]
    left_out = [
        take("h1", None, pitch_description="automatic_ball"),
        take("h1", None, pitch_description="automatic_strike"),
        take("h1", pitch_description="pitchout"),
        take("h1", plate_x_feet=None),
        take("h1", season=2024),
        swing("h1", "foul_bunt"),
        swing("h1", "missed_bunt"),
        swing("h1", "bunt_foul_tip"),
        swing("h1", "hit_into_play", is_bunt=True),
    ]
    assert scores([*kept, *left_out])[1] == scores(kept)[1]
    # A ball in play that Retrosheet says is not a bunt stays in.
    _, rows = scores([*kept, swing("h1", "hit_into_play", is_bunt=False)])
    assert rows["h1", "G1"]["pitches"] == 2


# The zone here runs from 1.379 to 3.621 feet with the ball's radius, and 0.829 feet each way.
@pytest.mark.parametrize(
    ("side", "x", "z", "column", "row"),
    [
        ("R", 0.0, 2.5, 4, 4),
        ("R", -0.8, 2.5, 3, 4),  # the catcher's left is inside to a right-handed hitter
        ("L", -0.8, 2.5, 5, 4),  # and outside to a left-handed one
        ("R", 0.8, 3.6, 5, 5),
        ("R", 0.85, 3.65, 6, 6),  # just off the plate and just above the zone
        ("R", 0.0, 1.4, 4, 3),
        ("R", 0.0, 1.35, 4, 2),
        ("R", -4.0, -1.0, 1, 1),  # everything far away shares the outer cells
        ("L", -4.0, 9.0, 7, 7),
    ],
)
def test_the_grid(side, x, z, column, row):
    here = {"batter_side": side, "plate_x_feet": x, "plate_z_feet": z}
    con, _ = scores([*[{**p, **here} for p in LEAGUE], take("h1", **here)])
    found = con.execute("select distinct grid_column, grid_row from pitches").fetchall()
    assert found == [(column, row)]


def test_a_rare_kind_of_pitch_is_pulled_toward_the_larger_group():
    # The middle on 0-0: fastballs are all taken (100), curveballs are all swung at (100).
    fastballs = [take("regular")] * 100
    curves = [swing("regular", pitch_type="CU")] * 100
    con, _ = scores([*fastballs, *curves, take("h1")])
    rates = dict(
        con.execute("""
            select pitch_group, swing_rate from pitch_averages
            where grid_column = 4 and grid_row = 4 and balls_before = 0 and strikes_before = 0
        """).fetchall()
    )
    # Over all pitch types he sees 50% swings, which counts as 200 pitches beside the 100.
    assert rates["fastball"] == pytest.approx((0 + 200 * 0.5) / 300)
    assert rates["breaking"] == pytest.approx((100 + 200 * 0.5) / 300)
    assert rates["offspeed"] == pytest.approx(0.5)  # nobody saw one


def test_games_are_scored_separately():
    _, rows = scores([*LEAGUE, take("h1"), swing("h1", game_id="G2", game_date="2025-05-02")])
    assert rows["h1", "G1"]["swings"] == 0
    assert rows["h1", "G2"]["swings"] == 1


def test_a_pitch_that_cannot_be_scored_is_an_error():
    # Nobody else ever took a pitch, so there is nothing to compare his take with.
    with pytest.raises(ValueError, match="without a score: 1"):
        scores([p for p in LEAGUE if "bat_speed" in p] + [take("h1")])


def test_woba_by_game_leaves_out_intentional_walks():
    plays = [
        ("h1", "G1", "at_bats", "home_runs"),
        ("h1", "G1", "at_bats"),
        ("h1", "G1", "walks"),
        ("h1", "G1", "walks", "intentional_walks"),
        ("h1", "G1", "sacrifice_flies"),
        ("h2", "G1", "at_bats", "singles"),
    ]
    con, _ = scores([*LEAGUE, take("h1"), take("h1", game_id="G2")], plays=plays)
    found = con.execute(
        "select game_id, woba_points::double, woba_denominator from games order by game_id"
    ).fetchall()
    assert found == [("G1", pytest.approx(2.7), 4), ("G2", 0, 0)]


def test_march_counts_with_april():
    con, _ = scores([*LEAGUE, take("h1", game_date="2025-03-20")])
    assert con.execute("select season_month from games").fetchall() == [(4,)]


def test_a_series_is_games_in_a_row_against_one_team_in_one_ballpark():
    # Two in Boston, one against New York there, New York at home, and Boston's park again.
    opponents = {
        "BOS202505010": "BOS",
        "BOS202505020": "BOS",
        "NYA202505030": "NYA",
        "TOR202505040": "NYA",
        "BOS202505050": "BOS",
    }
    pitches = [
        take("h1", game_id=game, game_date=f"2025-05-0{day}")
        for day, game in enumerate(opponents, start=1)
    ]
    plays = [("h1", game, "at_bats") for game in opponents]
    con, _ = scores([*LEAGUE, *pitches], plays=plays, opponents=opponents)
    found = con.execute("select series_number from games order by game_date").fetchall()
    assert [number for (number,) in found] == [1, 1, 2, 3, 4]


def test_chases_are_swings_outside_the_zone():
    outside, edge = {"plate_x_feet": 0.85}, {"plate_x_feet": 0.8}
    his = [
        take("h1"),
        take("h1", **outside),
        swing("h1", "foul", **outside),
        swing("h1", "swinging_strike", **outside),
        swing("h1", "foul_tip", **edge),
    ]
    league = [{**pitch, **spot} for pitch in LEAGUE for spot in ({}, outside, edge)]
    con, _ = scores([*league, *his, take("h1", game_id="G2")])
    found = con.execute(
        "select game_id, outside_pitches, chases, swings, misses from discipline order by game_id"
    ).fetchall()
    assert found == [("G1", 3, 2, 3, 2), ("G2", 0, 0, 0, 0)]
