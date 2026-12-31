"""Tests for the approach study's Stage 2 tests, on made-up seasons with a known answer."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies" / "approach"))
import stage2  # noqa: E402
from stage1 import Games  # noqa: E402
from stage2 import NAMES, WOBA  # noqa: E402


def seasons(talent, change=0.0, shared=0.0, noise=1.0, hitters=150, games=120, seed=1):
    """Hitters with 20 pitches and 4 plate appearances a game: six 20-game periods each.

    talent: how much hitters differ, the same in approach and in wOBA.
    change: how much each period differs from the hitter's own level, again in both.
    shared: luck that hits approach and wOBA in the same game, and nothing else.
    noise: luck of its own for every measure in every game.
    """
    rng = np.random.default_rng(seed)
    hitter = np.repeat(np.arange(hitters), games)
    period = np.arange(hitters * games) // 20
    true = rng.normal(0, talent, hitters)[hitter] + rng.normal(0, change, period.max() + 1)[period]
    luck = rng.normal(0, shared, len(hitter)) if shared else 0
    rate = true + luck + rng.normal(0, 1, (len(NAMES), len(hitter))) * noise
    bottom = np.full(rate.shape, 20.0)
    bottom[WOBA] = 4
    month = np.tile(4 + np.arange(games) // 20, hitters)
    return Games(hitter, month, np.full(len(hitter), 20.0), rate * bottom, bottom)


def approach(paired):
    return stage2.explain(paired)["approach"]


def test_periods_are_games_in_a_row_with_enough_pitches():
    hitter = np.array([0] * 7 + [1] * 5)
    pitches = np.array([200, 150, 60, 390, 5, 5, 300, 100, 300, 399, 1, 50])
    # Hitter 0's last game doesn't carry over to hitter 1.
    assert list(stage2.periods(hitter, pitches, 400)) == [0, 0, 0, 1, 1, 1, -1, 2, 2, 3, 3, -1]


def test_every_hitter_starts_with_an_odd_game():
    assert list(stage2.game_side(np.array([0, 0, 0, 1, 1]))) == [0, 1, 0, 0, 1]


def test_change_is_measured_from_all_his_other_games():
    # One hitter, three 20-game periods at 1, 2 and 6, so his other games average 4, 3.5 and 1.5.
    games = seasons(0, noise=0, hitters=1, games=60)
    games.top[:] = np.repeat([1.0, 2.0, 6.0], 20) * games.bottom
    paired = stage2.when(games)
    for side in (0, 1):
        assert paired.explainers[side, 0] == pytest.approx([-3, -1.5, 4.5])
        assert paired.woba[side] == pytest.approx([-3, -1.5, 4.5])


def test_who_finds_real_differences():
    assert approach(stage2.who(seasons(talent=1, noise=1e-4))) == pytest.approx(1)
    # 60 games a side leave noise of 1/60, so the true correlation is 0.1 / (0.1 + 1/60).
    found = approach(stage2.who(seasons(talent=0.1**0.5, hitters=1_000)))
    assert found == pytest.approx(0.857, abs=0.03)


def test_when_finds_real_changes():
    # A change of 0.1 (squared) in a period of 10 games a side. The normal adds a fifth to both the
    # change and the noise, so the true correlation is 0.1 / (0.1 + 1/10).
    found = approach(stage2.when(seasons(talent=1, change=0.1**0.5, hitters=1_000)))
    assert found == pytest.approx(0.5, abs=0.04)


def test_luck_shared_within_a_game_does_not_count():
    # Approach and wOBA rise and fall together in every game, but only by luck.
    games = seasons(talent=0, shared=3, hitters=1_000)
    assert abs(approach(stage2.who(games))) < 0.08
    assert abs(approach(stage2.when(games))) < 0.04


def test_when_is_not_fooled_by_who():
    # Good hitters stay good and bad ones stay bad. Nobody ever changes.
    games = seasons(talent=0.5, hitters=1_000)
    plain = approach(stage2.when(games))
    assert abs(plain) < 0.04
    # Pulling his normal toward the league adds a correlation that isn't about change.
    assert approach(stage2.when(games, pull=1)) > plain + 0.03
    assert approach(stage2.when(games, pull=4)) > plain + 0.15


def test_chase_and_whiff_together_match_a_regression():
    games = seasons(talent=0.3)
    games.top[NAMES.index("whiff")] -= 0.5 * games.top[NAMES.index("chase")]
    paired = stage2.who(games)
    r = []
    for x, woba in zip(paired.explainers[:, 4:], paired.woba, strict=True):
        columns = np.column_stack([np.ones(len(woba)), *x])
        fitted = columns @ np.linalg.lstsq(columns, woba)[0]
        r.append(np.corrcoef(fitted, woba)[0, 1])
    assert stage2.explain(paired)[stage2.TOGETHER] == pytest.approx(np.mean(r))


def test_a_period_without_a_plate_appearance_on_one_side_is_skipped():
    games = seasons(talent=1, hitters=2)
    side = stage2.game_side(games.hitter)
    first_period = (games.hitter == 0) & (np.arange(len(games.hitter)) < 20)
    games.top[WOBA, first_period & (side == 1)] = 0
    games.bottom[WOBA, first_period & (side == 1)] = 0
    paired = stage2.when(games)
    assert list(np.bincount(paired.hitter)) == [5, 6]
    assert np.isfinite(paired.explainers).all() and np.isfinite(paired.woba).all()


def test_the_interval_surrounds_the_answer():
    paired = stage2.when(seasons(talent=0.5, change=0.3))
    low, high = stage2.intervals(paired, 200, np.random.default_rng(1))["approach"]
    assert low < approach(paired) < high
    assert 0.05 < high - low < 0.4
