"""Run Stage 2's two tests on the real order of games (PLAN.md §7), building half only.

    uv run python studies/approach/run_stage2.py

Every run is logged in ATTEMPTS.md. The seed is fixed, so running it again gives the same answer.
Prints results over all hitters together, never one hitter's.
"""

from __future__ import annotations

import duckdb
import numpy as np
from stage1 import Games
from stage2 import TOGETHER, Paired, explain, intervals, load, when, who

from saber.config import get_settings

SEED = 2
DRAWS = 2_000
WHO_MARK, WHEN_MARK = 0.3, 0.10


def show(paired: Paired, rng: np.random.Generator) -> tuple[dict, dict]:
    """Print each explainer's correlation with wOBA and its 95% interval, and return both."""
    r, ranges = explain(paired), intervals(paired, DRAWS, rng)
    for name, value in r.items():
        low, high = ranges[name]
        print(f"  {name:<16} {value:>6.3f}  ({low:.3f} to {high:.3f})")
    return r, ranges


def report(games: Games) -> None:
    """Print both tests, then the variations. The approach row decides each test."""
    rng = np.random.default_rng(SEED)

    paired = who(games)
    print(f"Who is good? {len(paired.hitter)} hitters")
    r, _ = show(paired, rng)
    passed = r["approach"] >= WHO_MARK and r["approach"] > r[TOGETHER]
    print(f"  {'PASS' if passed else 'FAIL'}")

    paired = when(games)
    print(f"\nWhen is he better? {len(paired.hitter)} periods")
    r, ranges = show(paired, rng)
    passed = r["approach"] >= WHEN_MARK and ranges["approach"][0] > 0
    print(f"  {'PASS' if passed else 'CAN NOT TELL'}")

    for size in (300, 500):
        paired = when(games, size)
        print(f"\nVariation: periods of {size} pitches, {len(paired.hitter)} periods")
        show(paired, rng)


def main() -> None:
    path = get_settings().data_dir / "studies" / "approach" / "approach.duckdb"
    with duckdb.connect(str(path), read_only=True) as con:
        report(load(con))


if __name__ == "__main__":
    main()
