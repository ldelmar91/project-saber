"""Run Stage 1's three checks on the real order of games (PLAN.md §7), building half only.

    uv run python studies/approach/run_stage1.py

Every run is logged in ATTEMPTS.md. The seed is fixed, so running it again gives the same answer.
Prints results over all hitters together, never one hitter's.
"""

from __future__ import annotations

from dataclasses import replace

import duckdb
import numpy as np
from stage1 import (
    MOVES_MARK,
    NAMES,
    PARTS,
    Compared,
    Games,
    correlation,
    interval,
    load,
    month_and_next,
    moves,
    odd_and_even,
)

from saber.config import get_settings

SEED = 1
DRAWS = 2_000
SHUFFLES = 1_000
# Check 1: the measure that decides each part, and its pass mark.
MEASURED_MARKS = {"decisions": ("decisions", 0.5), "contact": ("contact", 0.5)}
MEASURED_MARKS["swing"] = ("bat_speed", 0.8)
STABLE_MARK = 0.4


def show(compared: Compared, names: list[str], rng: np.random.Generator) -> dict[str, float]:
    """Print each measure's correlation with its 95% interval, and return the correlations."""
    r = correlation(compared[0], compared[1])
    ranges = interval(compared, DRAWS, rng)
    for name in names:
        low, high = ranges[NAMES.index(name)]
        print(f"  {name:<10} {r[NAMES.index(name)]:.2f}  ({low:.2f} to {high:.2f})")
    return dict(zip(NAMES, r, strict=True))


def keep_parts(games: Games, parts: list[str]) -> Games:
    """Rebuild the approach score from only the parts that passed check 1."""
    top = games.top.copy()
    top[NAMES.index("approach")] = sum(games.top[NAMES.index(part)] for part in parts)
    return replace(games, top=top)


def verdict(passed: bool) -> str:
    return "PASS" if passed else "FAIL"


def report(games: Games) -> None:
    """Print the three checks, then the variations."""
    rng = np.random.default_rng(SEED)

    compared = odd_and_even(games)
    print(f"Check 1, measured well: {len(compared[2])} stretches, odd against even games")
    r = show(compared, NAMES, rng)
    kept = [part for part, (name, mark) in MEASURED_MARKS.items() if r[name] >= mark]
    for part in PARTS:
        print(f"  {part}: {verdict(part in kept)}")
    if not kept:
        return

    games = keep_parts(games, kept)
    compared = month_and_next(games)
    print(f"\nCheck 2, stable: {len(compared[2])} pairs of months. Score uses {', '.join(kept)}")
    r = show(compared, NAMES, rng)
    print(f"  {verdict(r['approach'] >= STABLE_MARK and r['approach'] > r['woba'])}")

    print("\nCheck 3, does it move: share of shuffles with smaller changes, and size of change")
    print("as a multiple of the usual shuffle")
    found = moves(games, SHUFFLES, rng)
    for part, (share, ratio) in found.items():
        print(f"  {part:<10} {share:.1%}  {ratio:.2f} times")
    print(f"  {verdict(any(found[part][0] > MOVES_MARK for part in kept))}")

    print("\nVariation: check 3, shuffling whole series")
    for part, (share, ratio) in moves(games, SHUFFLES, rng, by_series=True).items():
        print(f"  {part:<10} {share:.1%}  {ratio:.2f} times")
    for half in (300, 500):
        compared = odd_and_even(games, half)
        print(
            f"\nVariation: check 1 with {half} pitches in each half, {len(compared[2])} stretches"
        )
        show(compared, ["decisions", "contact", "bat_speed"], rng)


def main() -> None:
    path = get_settings().data_dir / "studies" / "approach" / "approach.duckdb"
    with duckdb.connect(str(path), read_only=True) as con:
        report(load(con))


if __name__ == "__main__":
    main()
