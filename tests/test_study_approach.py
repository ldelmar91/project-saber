"""Tests for the approach study's code, on made-up hitters."""

import importlib.util
from collections import Counter
from pathlib import Path

import duckdb
import pytest

STUDY = Path(__file__).resolve().parents[1] / "studies" / "approach"


def _load(name):
    spec = importlib.util.spec_from_file_location(f"approach_{name}", STUDY / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


split = _load("split")


def hitters(count, reverse=False):
    """Made-up hitters who saw 10, 11, 12... pitches; about half bat right, a third left."""
    made_up = [(f"p{i:03}", "RLRLRB"[i % 6], 10 + i) for i in range(count)]
    con = duckdb.connect()
    con.execute("create schema analytics")
    con.execute("create table analytics.dim_players (player_id varchar, bats varchar)")
    con.execute("create table analytics.fct_pitches (season integer, batter_id varchar)")
    for player_id, bats, pitches in reversed(made_up) if reverse else made_up:
        con.execute("insert into analytics.dim_players values (?, ?)", [player_id, bats])
        con.execute(
            "insert into analytics.fct_pitches select 2025, ? from range(?)", [player_id, pitches]
        )
    return con


def halves(rows):
    return {r["player_id"]: r["half"] for r in rows}


@pytest.mark.parametrize("count", [40, 41, 47])
def test_the_halves_are_even_overall_and_in_every_group(count):
    rows = split.split_hitters(hitters(count), [], min_pitches=10)
    assert len(rows) == count
    totals = Counter(r["half"] for r in rows)
    assert totals["building"] - totals["held_back"] == count % 2
    groups = Counter((r["bats"], r["pitches_third"], r["half"]) for r in rows)
    for bats, third in {key[:2] for key in groups}:
        assert abs(groups[bats, third, "building"] - groups[bats, third, "held_back"]) <= 1


def test_the_split_does_not_depend_on_row_order():
    rows = split.split_hitters(hitters(40), [], min_pitches=10)
    assert split.split_hitters(hitters(40, reverse=True), [], min_pitches=10) == rows


def test_an_example_goes_in_the_building_half_and_the_halves_stay_even():
    before = halves(split.split_hitters(hitters(40), [], min_pitches=10))
    example = next(player for player, half in before.items() if half == "held_back")
    after = halves(split.split_hitters(hitters(40), [example], min_pitches=10))
    assert after[example] == "building"
    assert Counter(after.values()) == Counter(before.values())
    # It swaps places with one hitter, and everyone else stays put.
    assert sum(before[player] != after[player] for player in before) == 2


def test_hitters_need_enough_pitches_in_that_season():
    con = hitters(40)
    con.execute("insert into analytics.fct_pitches select 2024, 'p000' from range(100)")
    rows = split.split_hitters(con, [], min_pitches=30)
    assert [r["player_id"] for r in rows] == [f"p{i:03}" for i in range(20, 40)]


def test_an_unknown_example_is_an_error():
    with pytest.raises(ValueError, match="nobody"):
        split.split_hitters(hitters(40), ["nobody"], min_pitches=10)


def test_a_saved_split_is_never_replaced(tmp_path):
    path = tmp_path / "split.csv"
    assert split.save_once(path, "first\n")
    assert not split.save_once(path, "first\n")
    with pytest.raises(ValueError, match="different split"):
        split.save_once(path, "second\n")
    assert path.read_text() == "first\n"
