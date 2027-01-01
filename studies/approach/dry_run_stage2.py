"""Stage 2's dry run: how often would each test find an effect of known size? (PLAN.md §7)

    uv run python studies/approach/dry_run_stage2.py

It never runs a test on the real games as they stand:
- "Who" is tried after dealing games out at random among all the hitters, so nobody is better than
  anybody else. Then hitters are given known differences.
- "When" is tried after putting each hitter's own games in a random order, so nobody changes. Then
  each period is given a known change.
"""

from __future__ import annotations

from dataclasses import replace

import duckdb
import numpy as np
from dry_run import dealt_out
from stage1 import Games, add_up, change_size, month_pairs, odd_and_even, shuffled_order
from stage2 import (
    EXPLAINERS,
    NAMES,
    PERIOD_PITCHES,
    TOGETHER,
    WOBA,
    Paired,
    explain,
    intervals,
    load,
    periods,
    when,
    who,
)

from saber.config import get_settings

SEED = 2026
WHO_MARK, WHEN_MARK = 0.3, 0.10
# How much hitters truly differ. wOBA's 30 points is an assumption, as in Stage 1's dry run. The
# rest are correlations between two sets of 400 pitches: Stage 1 found 0.52 for approach, and 0.6
# is assumed for chase rate and whiff rate.
WOBA_SPREAD = 0.030
TRUE_R_AT_400 = {"approach": 0.52, "chase": 0.6, "whiff": 0.6}
LINKS = [0.0, 0.2, 0.4, 0.5, 0.6, 0.7, 0.8]
SIMPLE_LINKS = [0.2, 0.4, 0.6]
# Planted changes for each period: approach in runs per 100 pitches, and wOBA in points.
APPROACH_CHANGES = [0.1, 0.15, 0.2, 0.3, 0.5]
WOBA_CHANGES = [0, 10, 20, 30, 50]
# Stage 1's review: the approach score's months changed 1.07 times as much as shuffled ones.
STAGE_1_CHANGE = 1.07


def who_rates(games: Games, runs: int, rng: np.random.Generator) -> dict:
    """What "who" finds when hitters' true approach and true wOBA are linked by a known amount.

    A link is the correlation we would see with endless pitches.
    """
    fakes = [dealt_out(games, rng) for _ in range(runs)]
    noise = [who(fake) for fake in fakes]
    # The spread of true ability that gives the known correlation between two sets of 400 pitches.
    halves = [odd_and_even(fake) for fake in fakes[:50]]
    luck = np.sqrt(np.mean([np.concatenate([a, b], axis=1).var(axis=1) for a, b, _ in halves], 0))
    spread = {
        name: luck[NAMES.index(name)] * np.sqrt(r / (1 - r)) for name, r in TRUE_R_AT_400.items()
    }
    hitters = int(games.hitter.max()) + 1
    draws = [rng.normal(0, 1, (4, hitters)) for _ in range(runs)]

    def planted(link: float, simple_link: float) -> list[dict[str, float]]:
        found = []
        for paired, (ability, own, a, b) in zip(noise, draws, strict=True):
            # Chase and whiff each carry half of their link, and are unrelated to each other.
            each = simple_link / np.sqrt(2)
            left = np.sqrt(1 - each**2)
            overlap = -(each**2) / left
            true = {
                "approach": link * ability + np.sqrt(1 - link**2) * own,
                "chase": each * ability + left * a,
                "whiff": each * ability + overlap * a + np.sqrt(left**2 - overlap**2) * b,
            }
            explainers = paired.explainers.copy()
            for name, values in true.items():
                explainers[:, EXPLAINERS.index(name)] += spread[name] * values[paired.hitter]
            woba = paired.woba + WOBA_SPREAD * ability[paired.hitter]
            found.append(explain(Paired(explainers, woba, paired.hitter)))
        return found

    result = {}
    for simple_link in SIMPLE_LINKS:
        for link in LINKS:
            found = planted(link, simple_link)
            approach = np.array([f["approach"] for f in found])
            simple = np.array([f[TOGETHER] for f in found])
            result[link, simple_link] = {
                "seen": approach.mean(),
                "simple seen": simple.mean(),
                "mark": (approach >= WHO_MARK).mean(),
                "pass": ((approach >= WHO_MARK) & (approach > simple)).mean(),
            }
    return result


def shuffled(games: Games, rng: np.random.Generator) -> Games:
    """Each hitter's own games in a random order."""
    order = shuffled_order(games.hitter, rng)
    return replace(
        games, pitches=games.pitches[order], top=games.top[:, order], bottom=games.bottom[:, order]
    )


def planted_alone(games: Games, rng: np.random.Generator) -> Games:
    """Games holding only a random change for each period, of usual size 1, in every measure."""
    period = periods(games.hitter, games.pitches, PERIOD_PITCHES)
    change = np.append(rng.normal(0, 1, period.max() + 1), 0)[period]  # -1 picks the final 0
    return replace(games, top=change * games.bottom)


def when_rates(games: Games, runs: int, points_per_run: float, rng: np.random.Generator) -> dict:
    """What "when" finds when each period's approach and wOBA change together by known amounts.

    points_per_run is what one run per 100 pitches is worth in points of wOBA. The "own worth"
    results change wOBA by exactly what the change in approach is worth.

    This is generous: approach explains every bit of the planted change in wOBA, and each change
    starts and stops exactly where the test's periods do.
    """
    pairs = []
    for _ in range(runs):
        fake = shuffled(games, rng)
        pairs.append((when(fake), when(planted_alone(fake, rng))))
    row = EXPLAINERS.index("approach")

    def planted(approach: float, points: float) -> list[Paired]:
        # Rates add up, so planting a change is adding its own result to the shuffled one.
        found = []
        for noise, plant in pairs:
            explainers = noise.explainers.copy()
            explainers[:, row] += approach / 100 * plant.explainers[:, row]
            found.append(Paired(explainers, noise.woba + points / 1000 * plant.woba, noise.hitter))
        return found

    def seen(paired: list[Paired]) -> np.ndarray:
        return np.array([explain(p)["approach"] for p in paired])

    chance = seen(planted(0, 0))
    result = {"luck": chance.std(), "chance": chance.mean()}
    for approach in APPROACH_CHANGES:
        amounts = {"own worth": approach * points_per_run} | {p: p for p in WOBA_CHANGES}
        for name, points in amounts.items():
            r = seen(planted(approach, points))
            result[approach, name] = {
                "seen": r.mean(),
                "pass": (r >= WHEN_MARK).mean(),
                "above zero": (r > 1.96 * chance.std()).mean(),
            }
    # Does a result at the mark also have its interval above zero, as the plan asks?
    near = [p for p in planted(0.5, 30) if explain(p)["approach"] >= WHEN_MARK][:20]
    lows = [intervals(p, 200, rng)["approach"][0] for p in near]
    result["mark is enough"] = float(np.mean(np.array(lows) > 0))
    return result


def drift_limits(games: Games, runs: int, rng: np.random.Generator) -> dict[float, float]:
    """How often a monthly drift in approach would have shown a larger change than Stage 1 saw."""
    row = [NAMES.index("approach")]
    first = month_pairs(games)
    months = []
    for _ in range(runs):
        fake = shuffled(games, rng)
        months.append(
            (
                add_up(fake.top[row], games.cell, games.cells),
                add_up(fake.bottom[row], games.cell, games.cells),
                rng.normal(0, 1, games.cells),
            )
        )
    usual = np.mean([change_size(top, bottom, first) for top, bottom, _ in months])
    return {
        size: float(
            np.mean(
                [
                    change_size(top + bottom * drift * size / 100, bottom, first)
                    > STAGE_1_CHANGE * usual
                    for top, bottom, drift in months
                ]
            )
        )
        for size in (0.05, 0.1, 0.15, 0.2, 0.3)
    }


def report(con: duckdb.DuckDBPyConnection) -> None:
    """Print the dry run's results, over all hitters together."""
    rng = np.random.default_rng(SEED)
    games = load(con)

    result = who_rates(games, 400, rng)
    print("WHO. Links are true correlations with wOBA, before luck blurs them")
    print("approach   r we'd    r >= 0.3   and beats chase and whiff, when their link is")
    print("link       see                  " + "   ".join(f"{link:.1f}" for link in SIMPLE_LINKS))
    for link in LINKS:
        cells = [result[link, simple] for simple in SIMPLE_LINKS]
        print(
            f"{link:.1f}        {cells[0]['seen']:.2f}      {cells[0]['mark']:>4.0%}       "
            + "  ".join(f"{cell['pass']:>4.0%}" for cell in cells)
        )
    seen = "  ".join(f"{result[0.0, simple]['simple seen']:.2f}" for simple in SIMPLE_LINKS)
    print(f"r we'd see for chase and whiff:  {seen}")

    # A run is worth this many points of wOBA when it is spread over 100 pitches.
    pitches, appearances = games.pitches.sum(), games.bottom[WOBA].sum()
    scale = con.execute("select woba_scale from season_scale").fetchall()[0][0]
    points_per_run = 1000 * scale * pitches / appearances / 100

    result = when_rates(games, 400, points_per_run, rng)
    print(f"\nWHEN. With no change planted, r averages {result['chance']:.3f} and usually")
    print(f"varies by {result['luck']:.3f}. At the mark, the interval is above zero in ", end="")
    print(f"{result['mark is enough']:.0%} of tries.")
    print("Each cell: r we'd see, chance of r >= 0.10, chance of an interval above zero")
    print("approach   changes wOBA by           changes wOBA by this many points")
    print("change     its own worth             " + "".join(f"{p:<18}" for p in WOBA_CHANGES))
    for approach in APPROACH_CHANGES:
        cells = [result[approach, name] for name in ["own worth", *WOBA_CHANGES]]
        texts = [f"{c['seen']:>5.2f} {c['pass']:>4.0%} {c['above zero']:>4.0%}" for c in cells]
        print(f"{approach:.2f}   {approach * points_per_run:>4.0f} points: " + "   ".join(texts))

    print("\nChance that a monthly drift in approach would have looked larger than Stage 1 saw")
    for size, share in drift_limits(games, 500, rng).items():
        print(f"  {size:.2f} runs per 100 pitches: {share:.0%}")


def main() -> None:
    settings = get_settings()
    path = settings.data_dir / "studies" / "approach" / "approach.duckdb"
    with duckdb.connect() as con:
        con.execute(f"attach '{settings.db_path.as_posix()}' as warehouse (read_only)")
        con.execute(f"attach '{path.as_posix()}' as study (read_only)")
        con.execute(
            "create temp view season_scale as "
            "select woba_scale from warehouse.analytics.season_constants where season = 2025"
        )
        con.execute("use study")
        report(con)


if __name__ == "__main__":
    main()
