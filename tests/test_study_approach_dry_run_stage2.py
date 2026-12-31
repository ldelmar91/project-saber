"""Tests that Stage 2's dry run plants what it says it plants, on made-up seasons."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies" / "approach"))
import dry_run_stage2 as dry  # noqa: E402
import stage2  # noqa: E402
from stage1 import Games  # noqa: E402


@pytest.fixture
def games():
    """150 hitters, 120 games of 20 pitches and 4 plate appearances, and nothing but noise."""
    rng = np.random.default_rng(5)
    hitter = np.repeat(np.arange(150), 120)
    bottom = np.full((len(stage2.NAMES), len(hitter)), 20.0)
    bottom[stage2.WOBA] = 4
    rate = rng.normal(0, 0.05, bottom.shape)
    rate[stage2.WOBA] *= 5
    month = np.tile(4 + np.arange(120) // 20, 150)
    return Games(hitter, month, np.full(len(hitter), 20.0), rate * bottom, bottom)


def test_planting_after_the_test_is_the_same_as_planting_in_the_games(games):
    plant = dry.planted_alone(games, np.random.default_rng(1))
    both = stage2.when(dry.replace(games, top=games.top + 3 * plant.top))
    noise, alone = stage2.when(games), stage2.when(plant)
    assert both.explainers == pytest.approx(noise.explainers + 3 * alone.explainers)
    assert both.woba == pytest.approx(noise.woba + 3 * alone.woba)


def test_who_finds_the_link_it_was_given(games, monkeypatch):
    # With almost no luck left, the link we see is the link we planted.
    quiet = dry.replace(games, top=games.top * 1e-3)
    monkeypatch.setattr(
        dry, "TRUE_R_AT_400", {"approach": 0.9999, "chase": 0.9999, "whiff": 0.9999}
    )
    monkeypatch.setattr(dry, "LINKS", [0.0, 0.6])
    monkeypatch.setattr(dry, "SIMPLE_LINKS", [0.4, 0.8])
    result = dry.who_rates(quiet, 60, np.random.default_rng(2))
    assert result[0.0, 0.4]["seen"] == pytest.approx(0, abs=0.04)
    assert result[0.6, 0.4]["seen"] == pytest.approx(0.6, abs=0.04)
    assert result[0.6, 0.4]["simple seen"] == pytest.approx(0.4, abs=0.04)
    assert result[0.6, 0.8]["simple seen"] == pytest.approx(0.8, abs=0.04)
    assert result[0.6, 0.4]["pass"] > 0.95 and result[0.6, 0.8]["pass"] < 0.05


def test_when_finds_large_changes_and_rarely_a_missing_one(games, monkeypatch):
    monkeypatch.setattr(dry, "APPROACH_CHANGES", [5])
    monkeypatch.setattr(dry, "WOBA_CHANGES", [0, 300])
    result = dry.when_rates(games, 60, 60, np.random.default_rng(3))
    assert abs(result["chance"]) < 0.02
    assert result[5, 0]["pass"] < 0.1
    assert result[5, 300]["pass"] == 1
    assert result[5, "own worth"] == result[5, 300]  # 5 runs, at 60 points each


def test_a_large_drift_would_have_been_seen(games):
    # A month here has 400 pitches of luck worth 0.05 / sqrt(20), or 1.1 runs per 100 pitches.
    limits = dry.drift_limits(games, 60, np.random.default_rng(4))
    assert list(limits.values()) == sorted(limits.values())
