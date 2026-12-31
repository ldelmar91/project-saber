"""Tests that the approach study's dry run plants what it says it plants, on made-up seasons."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies" / "approach"))
import dry_run  # noqa: E402
from stage1 import NAMES, Games  # noqa: E402


@pytest.fixture
def games():
    """60 hitters, 150 games of 20 pitches each, and nothing but noise."""
    rng = np.random.default_rng(3)
    hitter = np.repeat(np.arange(60), 150)
    month = np.tile(4 + np.arange(150) // 25, 60)
    pitches = np.full(len(hitter), 20.0)
    bottom = np.tile(pitches, (len(NAMES), 1))
    return Games(hitter, month, pitches, rng.normal(0, 1, bottom.shape) * bottom, bottom)


def test_dealing_out_games_keeps_each_game_whole(games):
    fake = dry_run.dealt_out(games, np.random.default_rng(1))
    assert (fake.hitter == games.hitter).all()
    before = {tuple(game) for game in games.top.T}
    assert {tuple(game) for game in fake.top.T} == before


@pytest.mark.parametrize("true_r", [0.3, 0.6, 0.8])
def test_planted_differences_have_the_correlation_they_claim(games, true_r):
    result = dry_run.hitter_differences(games, 60, np.random.default_rng(1))
    assert result["half", true_r].mean(axis=0) == pytest.approx(true_r, abs=0.05)
    approach = result["month", true_r][:, NAMES.index("approach")]
    assert approach.mean() == pytest.approx(true_r, abs=0.05)


def test_planted_slumps_last_one_month_for_a_quarter_of_hitters():
    change = dry_run.planted_changes(4_000, "slump", np.random.default_rng(1))
    assert set(np.unique(change.sum(axis=1))) == {-1, 0}
    assert (change.sum(axis=1) == -1).mean() == pytest.approx(0.25, abs=0.03)


def test_change_check_finds_large_changes_and_rarely_a_missing_one(games, monkeypatch):
    # One game's noise is 100 runs per 100 pitches here, so the sizes are large too.
    monkeypatch.setattr(dry_run, "SIZES", [0.01, 40])
    result = dry_run.month_changes(games, 200, np.random.default_rng(1))
    assert result["drift", 40, "first"].min() == 1
    assert result["drift", 0.01, "first"].max() < 0.15
    assert result["false alarm", "strict"] < result["false alarm", "first"]
