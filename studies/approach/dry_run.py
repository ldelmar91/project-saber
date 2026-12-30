"""Stage 1's dry run: how often would each check find an effect of known size? (PLAN.md §7)

    uv run python studies/approach/dry_run.py

It never runs a check on the real games as they stand:
- Checks 1 and 2 ask whether hitters differ. So games are first dealt out at random among all the
  hitters, which leaves nobody better than anybody else. Then known differences are added.
- Check 3 asks whether a hitter changes. So each hitter's own games are put in a random order,
  which leaves no change. Then known changes are added.
"""

from __future__ import annotations

import duckdb
import numpy as np
from stage1 import (
    MONTHS,
    NAMES,
    PARTS,
    Games,
    add_up,
    change_size,
    correlation,
    half_groups,
    load,
    month_pairs,
    moves,
    shuffled_order,
)

from saber.config import get_settings

SEED = 2025
TRUE_R = [0.2, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.8, 0.85, 0.9]
# How much hitters' true wOBA is assumed to vary: a standard deviation of 30 points.
WOBA_SPREAD = 0.030
# Changes to plant: runs per 100 pitches for every part. main() also gives them in plain units.
SIZES = [0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.6, 0.8, 1.0, 1.5]


def dealt_out(games: Games, rng: np.random.Generator) -> Games:
    """Every game goes to a random hitter's slot, so no hitter is truly different from another."""
    order = rng.permutation(len(games.hitter))
    return Games(
        games.hitter,
        games.month,
        games.pitches[order],
        games.top[:, order],
        games.bottom[:, order],
    )


def hitter_differences(games: Games, runs: int, rng: np.random.Generator) -> dict:
    """Pass rates of checks 1 and 2 when the true correlation is known.

    A planted spread s gives a true correlation of s² / (s² + n²), where n² is the noise in one
    half (check 1) or one month (check 2).
    """
    halves, pairs = [], []
    for _ in range(runs):
        fake = dealt_out(games, rng)
        group = half_groups(fake.hitter, fake.pitches)
        groups = group.max() + 1
        rate = add_up(fake.top, group, groups) / add_up(fake.bottom, group, groups)
        owner = np.zeros(groups, dtype=int)
        owner[group[group >= 0]] = fake.hitter[group >= 0]
        halves.append((rate[:, ::2], rate[:, 1::2], owner[::2]))

        first = month_pairs(fake)
        top = add_up(fake.top, fake.cell, fake.cells)
        bottom = add_up(fake.bottom, fake.cell, fake.cells)
        before = top[:, first] / bottom[:, first]
        after = top[:, first + 1] / bottom[:, first + 1]
        pairs.append((before, after, first // len(MONTHS)))

    hitters = int(games.hitter.max()) + 1
    talent = [rng.normal(0, 1, (len(NAMES), hitters)) for _ in range(runs)]

    def noise(samples: list) -> np.ndarray:
        both = [np.concatenate([a, b], axis=1).var(axis=1) for a, b, _ in samples]
        return np.sqrt(np.mean(both, axis=0))

    def found(samples: list, spread: np.ndarray) -> np.ndarray:
        return np.array(
            [
                correlation(a + spread[:, None] * t[:, who], b + spread[:, None] * t[:, who])
                for (a, b, who), t in zip(samples, talent, strict=True)
            ]
        )

    half_noise, month_noise = noise(halves), noise(pairs)
    woba = NAMES.index("woba")
    result = {"stretches": np.mean([len(h[2]) for h in halves])}
    result["pairs"] = np.mean([len(p[2]) for p in pairs])
    result["woba_true_r"] = WOBA_SPREAD**2 / (WOBA_SPREAD**2 + month_noise[woba] ** 2)
    for true_r in TRUE_R:
        scale = np.sqrt(true_r / (1 - true_r))
        result["half", true_r] = found(halves, half_noise * scale)
        spread = month_noise * scale
        spread[woba] = WOBA_SPREAD
        result["month", true_r] = found(pairs, spread)
    return result


def planted_changes(hitters: int, kind: str, rng: np.random.Generator) -> np.ndarray:
    """A change of size 1 for each hitter and month.

    drift: every hitter's level moves every month, by a random amount whose usual size is 1.
    slump: one hitter in four is worse by 1 for one month.
    """
    if kind == "drift":
        return rng.normal(0, 1, (hitters, len(MONTHS)))
    change = np.zeros((hitters, len(MONTHS)))
    who = np.nonzero(rng.random(hitters) < 0.25)[0]
    change[who, rng.integers(0, len(MONTHS), len(who))] = -1
    return change


def month_changes(games: Games, runs: int, rng: np.random.Generator) -> dict:
    """How often check 3 finds a planted change, and how often it finds one that isn't there."""
    rows = [NAMES.index(part) for part in PARTS]
    first = month_pairs(games)
    hitters = int(games.hitter.max()) + 1

    def shuffled_months() -> tuple[np.ndarray, np.ndarray]:
        order = shuffled_order(games.hitter, rng)
        return (
            add_up(games.top[rows][:, order], games.cell, games.cells),
            add_up(games.bottom[rows][:, order], games.cell, games.cells),
        )

    chance = np.array([change_size(*shuffled_months(), first) for _ in range(2 * runs)])
    # The plan's mark for each part, and a stricter one that allows for looking at three parts.
    marks = {"plan": np.quantile(chance, 0.95, axis=0)}
    marks["strict"] = np.quantile(chance, 1 - 0.05 / 3, axis=0)

    fresh = [shuffled_months() for _ in range(runs)]
    result = {}
    unchanged = np.array([change_size(top, bottom, first) for top, bottom in fresh])
    for name, mark in marks.items():
        result["false alarm", name] = (unchanged > mark).any(axis=1).mean()
    for kind in ("drift", "slump"):
        plants = [planted_changes(hitters, kind, rng).ravel() for _ in range(runs)]
        for size in SIZES:
            sizes = np.array(
                [
                    change_size(top + bottom * plant * size / 100, bottom, first)
                    for (top, bottom), plant in zip(fresh, plants, strict=True)
                ]
            )
            for name, mark in marks.items():
                result[kind, size, name] = (sizes > mark).mean(axis=0)
    return result


def whole_check(games: Games, size: float, runs: int, rng: np.random.Generator) -> np.ndarray:
    """Check 3 exactly as it will be run, shuffles and all, on a planted drift.

    month_changes saves time by reusing one set of shuffles, so this confirms its answer.
    """
    found = []
    for _ in range(runs):
        order = shuffled_order(games.hitter, rng)
        top, bottom = games.top[:, order].copy(), games.bottom[:, order]
        plant = planted_changes(int(games.hitter.max()) + 1, "drift", rng).ravel()
        for part in PARTS:
            row = NAMES.index(part)
            top[row] += bottom[row] * plant[games.cell] * size / 100
        fake = Games(games.hitter, games.month, games.pitches[order], top, bottom)
        found.append([share > 0.95 for share in moves(fake, 100, rng).values()])
    return np.mean(found, axis=0)


def report(con: duckdb.DuckDBPyConnection) -> None:
    """Print the dry run's results, over all hitters together."""
    rng = np.random.default_rng(SEED)
    games = load(con)

    result = hitter_differences(games, 300, rng)
    print(f"Check 1, about {result['stretches']:.0f} stretches. Chance of passing, by true r:")
    print("true r  decisions 0.5  contact 0.5  bat speed 0.8")
    for true_r in TRUE_R:
        r = result["half", true_r]
        passed = [
            (r[:, NAMES.index(name)] >= mark).mean()
            for name, mark in (("decisions", 0.5), ("contact", 0.5), ("bat_speed", 0.8))
        ]
        print(f"{true_r:>6.2f}  {passed[0]:>13.0%}  {passed[1]:>11.0%}  {passed[2]:>13.0%}")

    print(f"\nCheck 2, about {result['pairs']:.0f} pairs of months; wOBA's true r is ", end="")
    print(f"{result['woba_true_r']:.2f}, if hitters vary by 30 points.")
    print("true r  r >= 0.4  and above wOBA's")
    for true_r in TRUE_R:
        r = result["month", true_r]
        approach, woba = r[:, NAMES.index("approach")], r[:, NAMES.index("woba")]
        both = (approach >= 0.4) & (approach > woba)
        print(f"{true_r:>6.2f}  {(approach >= 0.4).mean():>8.0%}  {both.mean():>16.0%}")

    result = month_changes(games, 1_000, rng)
    print("\nCheck 3, when nothing changed: chance that at least one of three parts passes")
    for name in ("plan", "strict"):
        print(f"  {name}: {result['false alarm', name]:.1%}")
    miss_runs, swing_share, mph_runs = con.execute("""
        select
            (select sum(c.miss_cost) / count(*) from pitches as p inner join miss_costs as c
                on c.scored_fold = p.fold and c.balls_before = p.balls_before
                and c.strikes_before = p.strikes_before
                where p.is_scored and p.is_swing),
            (select avg(is_swing::integer) from pitches where is_scored),
            (select avg(runs_per_mph) from bat_speed_values)
    """).fetchall()[0]
    print("Chance of finding a change, by size in runs per 100 pitches")
    print("              plan's mark                 stricter mark")
    print("kind   size   decisions contact swing     decisions contact swing   same as")
    for kind in ("drift", "slump"):
        for size in SIZES:
            plan, strict = (result[kind, size, name] for name in ("plan", "strict"))
            whiff = size / swing_share / miss_runs
            mph = size / 100 / swing_share / mph_runs
            print(
                f"{kind}  {size:>4.2f}  "
                + "  ".join(f"{share:>7.0%}" for share in plan)
                + "     "
                + "  ".join(f"{share:>7.0%}" for share in strict)
                + f"   {whiff:.1f} points of whiff rate, or {mph:.1f} mph"
            )
    shares = "  ".join(f"{share:.0%}" for share in whole_check(games, 0.1, 150, rng))
    print(f"The whole check, with its own shuffles, on a drift of 0.10: {shares}")


def main() -> None:
    path = get_settings().data_dir / "studies" / "approach" / "approach.duckdb"
    with duckdb.connect(str(path), read_only=True) as con:
        report(con)


if __name__ == "__main__":
    main()
