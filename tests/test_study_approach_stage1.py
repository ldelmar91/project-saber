"""Tests for the approach study's Stage 1 checks, on made-up seasons."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

STUDY = Path(__file__).resolve().parents[1] / "studies" / "approach"
_spec = importlib.util.spec_from_file_location("approach_stage1", STUDY / "stage1.py")
stage1 = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = stage1  # dataclasses look their module up here
_spec.loader.exec_module(stage1)


def seasons(level, noise=0.0, hitters=40, games=150, seed=1):
    """25 games a month and 20 pitches a game. level(hitter, month) is his true rate."""
    rng = np.random.default_rng(seed)
    hitter = np.repeat(np.arange(hitters), games)
    month = np.tile(4 + np.arange(games) // 25, hitters)
    pitches = np.full(len(hitter), 20.0)
    true = np.array([level(h, m) for h, m in zip(hitter, month, strict=True)], dtype=float)
    rate = true + rng.normal(0, 1, (len(stage1.NAMES), len(hitter))) * noise
    bottom = np.tile(pitches, (len(stage1.NAMES), 1))
    return stage1.Games(hitter, month, pitches, rate * bottom, bottom)


def r(compared):
    """The first measure's correlation."""
    return stage1.correlation(*compared[:2])[0]


def test_months_are_measured_from_their_average():
    games = stage1.subtract_months(seasons(lambda h, m: 10 * m + h))
    rate = games.top[0] / games.bottom[0]
    # Hitters 0 to 39 average 19.5, and the month's own level is gone.
    assert rate[games.hitter == 0] == pytest.approx(-19.5)
    assert rate[games.hitter == 39] == pytest.approx(19.5)


def test_stretches_have_400_pitches_in_odd_and_in_even_games():
    hitter = np.array([0] * 45 + [1] * 39)
    group = stage1.half_groups(hitter, np.full(84, 20.0))
    assert list(group[:4]) == [0, 1, 0, 1]
    assert list(np.bincount(group[group >= 0])) == [20, 20]
    assert (group[40:] == -1).all()  # five games left over, and a hitter one game short


def test_a_second_stretch_starts_after_the_first():
    group = stage1.half_groups(np.zeros(80, dtype=int), np.full(80, 20.0))
    assert list(np.bincount(group)) == [20, 20, 20, 20]
    assert group[39] == 1 and group[40] == 2


def test_real_differences_between_hitters_are_measured_well_and_stable():
    games = seasons(lambda h, m: h)
    assert r(stage1.odd_and_even(games)) == pytest.approx(1)
    assert r(stage1.month_and_next(games)) == pytest.approx(1)


def test_noise_is_neither():
    games = seasons(lambda h, m: 0, noise=1, hitters=300)
    assert abs(r(stage1.odd_and_even(games))) < 0.15
    assert abs(r(stage1.month_and_next(games))) < 0.15


def test_month_pairs_need_200_pitches_in_both_months():
    games = seasons(lambda h, m: 0, hitters=2)
    games.pitches[(games.hitter == 1) & (games.month == 6)] = 7.9  # 197.5 in the month
    pairs = [(int(c) // 6, int(c) % 6 + 4) for c in stage1.month_pairs(games)]
    assert pairs == [(0, 4), (0, 5), (0, 6), (0, 7), (0, 8), (1, 4), (1, 7), (1, 8)]


def test_change_size_weights_pairs_by_their_pitches():
    top = np.array([[0.0, 100.0, 0.0, 30.0]])
    bottom = np.array([[100.0, 100.0, 10.0, 10.0]])
    # Changes of 1 and 3, with weights of 50 and 5.
    size = stage1.change_size(top, bottom, np.array([0, 2]))
    assert size == pytest.approx([(50 * 1 + 5 * 9) / 55])


def test_shuffling_keeps_every_hitters_own_games():
    hitter = np.repeat(np.arange(5), 30)
    order = stage1.shuffled_order(hitter, np.random.default_rng(1))
    assert (hitter[order] == hitter).all()
    assert sorted(order) == list(range(150)) and list(order) != list(range(150))


def test_moves_finds_changes_and_not_steady_differences():
    rng = np.random.default_rng(2)
    changing = seasons(lambda h, m: h + (m % 2) * 0.5, noise=1)
    assert min(share for share, _ in stage1.moves(changing, 100, rng).values()) > 0.95
    # Without change, the share is spread evenly from 0 to 1.
    steady = [
        stage1.moves(seasons(lambda h, m: h, noise=1, hitters=10, seed=s), 50, rng)["contact"][0]
        for s in range(40)
    ]
    assert 0.35 < np.mean(steady) < 0.65
    assert np.mean(np.array(steady) > 0.95) < 0.2


def test_the_interval_keeps_a_hitters_months_together():
    rng = np.random.default_rng(4)
    values = rng.normal(0, 1, (1, 50))
    a, b = values, values * 0.5 + rng.normal(0, 1, (1, 50))
    owner = np.arange(50)
    low, high = stage1.interval((a, b, owner), 400, np.random.default_rng(5))[0]
    assert low < stage1.correlation(a, b)[0] < high
    # Ten copies of each hitter are not more evidence, so the interval doesn't shrink.
    copies = (np.tile(a, 10), np.tile(b, 10), np.tile(owner, 10))
    again = stage1.interval(copies, 400, np.random.default_rng(5))[0]
    assert again == pytest.approx([low, high])


def with_series(games, length=3):
    games.series = np.concatenate(
        [np.arange(count) // length for count in np.bincount(games.hitter)]
    )
    return games


def test_shuffling_series_keeps_each_one_in_a_piece():
    games = with_series(seasons(lambda h, m: 0, hitters=3))
    order = stage1.shuffled_series(games, np.random.default_rng(1))
    assert (games.hitter[order] == games.hitter).all()
    series = order.reshape(-1, 3)
    assert (np.diff(series, axis=1) == 1).all() and (series[:, 0] % 3 == 0).all()
    assert list(order) != list(range(450))


def test_shuffling_series_is_not_fooled_by_ballparks():
    # Every series has its own level, as a ballpark would give it, and no hitter ever changes.
    rng = np.random.default_rng(6)
    single, series = [], []
    for seed in range(30):
        games = with_series(seasons(lambda h, m: 0, noise=0.5, hitters=20, seed=seed))
        park = np.repeat(rng.normal(0, 1, len(games.hitter) // 3), 3)
        games.top += park * games.bottom
        single.append(stage1.moves(games, 60, rng)["contact"][0])
        series.append(stage1.moves(games, 60, rng, by_series=True)["contact"][0])
    assert np.mean(np.array(single) > 0.95) > 0.6
    assert np.mean(np.array(series) > 0.95) < 0.25
