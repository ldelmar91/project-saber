"""Stage 1's three checks (PLAN.md §7): is approach measured well, is it stable, does it move?

These are the tests themselves. dry_run.py tries them on shuffled games, and run_stage1.py runs
them once on the real order of games.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import duckdb
import numpy as np

# Each measure is a rate: the sum of one column over the sum of another.
MEASURES = {
    "decisions": ("decision_runs", "pitches"),
    "contact": ("contact_runs", "pitches"),
    "swing": ("swing_runs", "pitches"),
    "approach": ("decision_runs + contact_runs + swing_runs", "pitches"),
    "bat_speed": ("extra_bat_speed", "tracked_swings"),
    "woba": ("woba_points", "woba_denominator"),
}
NAMES = list(MEASURES)
PARTS = ["decisions", "contact", "swing"]
MONTHS = range(4, 10)
HALF_PITCHES = 400
MONTH_PITCHES = 200
# 5% shared among the three parts, because any one of them can pass check 3.
MOVES_MARK = 1 - 0.05 / 3


@dataclass
class Games:
    """One entry per hitter and game, sorted by hitter and then by date.

    top and bottom hold every measure: a row per measure, a column per game.
    """

    hitter: np.ndarray
    month: np.ndarray
    pitches: np.ndarray
    top: np.ndarray
    bottom: np.ndarray
    series: np.ndarray | None = None

    @property
    def cell(self) -> np.ndarray:
        """A number for each hitter and month together."""
        return self.hitter * len(MONTHS) + self.month - MONTHS[0]

    @property
    def cells(self) -> int:
        return (int(self.hitter.max()) + 1) * len(MONTHS)


def load(con: duckdb.DuckDBPyConnection) -> Games:
    """Read the games table, with each month's average over all hitters subtracted (PLAN.md §5)."""
    columns = ", ".join(
        f"{top} as top_{name}, {bottom}::double as bottom_{name}"
        for name, (top, bottom) in MEASURES.items()
    )
    table = con.execute(f"""
        select
            dense_rank() over (order by player_id) - 1 as hitter, season_month, pitches,
            series_number,
            {columns}
        from games order by player_id, game_date, game_id
    """).fetchnumpy()
    top = np.array([table[f"top_{name}"] for name in NAMES], dtype=float)
    bottom = np.array([table[f"bottom_{name}"] for name in NAMES], dtype=float)
    games = Games(
        np.asarray(table["hitter"], dtype=int),
        np.asarray(table["season_month"], dtype=int),
        np.asarray(table["pitches"], dtype=float),
        top,
        bottom,
        np.asarray(table["series_number"], dtype=int),
    )
    return subtract_months(games)


def subtract_months(games: Games) -> Games:
    """Measure every game from its month's average, so warm weather isn't improvement."""
    top = games.top.copy()
    for month in np.unique(games.month):
        here = games.month == month
        average = games.top[:, here].sum(axis=1) / games.bottom[:, here].sum(axis=1)
        top[:, here] -= average[:, None] * games.bottom[:, here]
    return replace(games, top=top)


def add_up(values: np.ndarray, group: np.ndarray, groups: int) -> np.ndarray:
    """Sum each row of values by group. Games with group -1 are left out."""
    used = group >= 0
    return np.array([np.bincount(group[used], row[used], minlength=groups) for row in values])


def half_groups(
    hitter: np.ndarray, pitches: np.ndarray, half_pitches: int = HALF_PITCHES
) -> np.ndarray:
    """Cut each season into stretches of odd and even games, with enough pitches in each.

    Returns a group for every game: 2k for stretch k's odd games, 2k + 1 for its even games, and -1
    for games left over at the end of a season.
    """
    group = np.full(len(hitter), -1)
    stretch = 0
    start, seen = 0, [0.0, 0.0]
    for i in range(len(hitter)):
        if i > 0 and hitter[i] != hitter[i - 1]:
            start, seen = i, [0.0, 0.0]
        seen[(i - start) % 2] += pitches[i]
        if min(seen) >= half_pitches:
            group[start : i + 1] = 2 * stretch + np.arange(i + 1 - start) % 2
            stretch += 1
            start, seen = i + 1, [0.0, 0.0]
    return group


def correlation(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The correlation of each row of a with the same row of b."""
    a = a - a.mean(axis=1, keepdims=True)
    b = b - b.mean(axis=1, keepdims=True)
    return (a * b).sum(axis=1) / np.sqrt((a**2).sum(axis=1) * (b**2).sum(axis=1))


# Two sets of rates to compare, a row per measure, and the hitter each column belongs to.
Compared = tuple[np.ndarray, np.ndarray, np.ndarray]


def odd_and_even(games: Games, half_pitches: int = HALF_PITCHES) -> Compared:
    """Check 1 compares each measure in odd games with the same hitter's even games."""
    group = half_groups(games.hitter, games.pitches, half_pitches)
    groups = group.max() + 1
    rate = add_up(games.top, group, groups) / add_up(games.bottom, group, groups)
    owner = np.zeros(groups, dtype=int)
    owner[group[group >= 0]] = games.hitter[group >= 0]
    return rate[:, ::2], rate[:, 1::2], owner[::2]


def month_pairs(games: Games) -> np.ndarray:
    """The first cell of every pair of neighboring months with 200 or more pitches in both."""
    pitches = np.bincount(games.cell, games.pitches, minlength=games.cells)
    enough = (pitches >= MONTH_PITCHES).reshape(-1, len(MONTHS))
    rows, months = np.nonzero(enough[:, :-1] & enough[:, 1:])
    return rows * len(MONTHS) + months


def month_and_next(games: Games) -> Compared:
    """Check 2 compares each measure in one month with the same hitter's next month."""
    first = month_pairs(games)
    top = add_up(games.top, games.cell, games.cells)
    bottom = add_up(games.bottom, games.cell, games.cells)
    before = top[:, first] / bottom[:, first]
    after = top[:, first + 1] / bottom[:, first + 1]
    return before, after, first // len(MONTHS)


def interval(compared: Compared, draws: int, rng: np.random.Generator) -> np.ndarray:
    """A 95% interval for each measure's correlation: a row per measure, with low and high.

    Hitters are redrawn at random with everything of theirs kept together, because one hitter's
    months aren't separate evidence.
    """
    a, b, owner = compared
    columns = [np.nonzero(owner == hitter)[0] for hitter in np.unique(owner)]
    found = []
    for _ in range(draws):
        drawn = np.concatenate([columns[i] for i in rng.integers(0, len(columns), len(columns))])
        found.append(correlation(a[:, drawn], b[:, drawn]))
    return np.quantile(found, [0.025, 0.975], axis=0).T


def change_size(top: np.ndarray, bottom: np.ndarray, first: np.ndarray) -> np.ndarray:
    """The average squared month-to-month change of each row, given sums by hitter and month.

    A change between two well-measured months counts for more than one between two short ones.
    """
    n1, n2 = bottom[..., first], bottom[..., first + 1]
    change = top[..., first + 1] / n2 - top[..., first] / n1
    weight = n1 * n2 / (n1 + n2)
    return (weight * change**2).sum(axis=-1) / weight.sum(axis=-1)


def shuffled_order(hitter: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """A new order of games in which every hitter keeps his own games."""
    return np.argsort(hitter + rng.random(len(hitter)))


def shuffled_series(games: Games, rng: np.random.Generator) -> np.ndarray:
    """As shuffled_order, but whole series change places and stay in one piece."""
    starts = np.ones(len(games.hitter), dtype=bool)
    starts[1:] = (np.diff(games.hitter) != 0) | (np.diff(games.series) != 0)
    series = np.cumsum(starts) - 1
    place = games.hitter + rng.random(series[-1] + 1)[series]
    return np.argsort(place, kind="stable")  # stable: games in a series keep their order


def moves(
    games: Games, shuffles: int, rng: np.random.Generator, by_series: bool = False
) -> dict[str, tuple[float, float]]:
    """Check 3, for each part: the share of shuffled seasons whose months change less than the
    real ones, and the real size of change as a multiple of the usual shuffled one.

    A share above MOVES_MARK means the part moves more than chance alone explains.
    """
    rows = [NAMES.index(part) for part in PARTS]
    top, bottom = games.top[rows], games.bottom[rows]
    first = month_pairs(games)

    def size(order: np.ndarray | slice) -> np.ndarray:
        return change_size(
            add_up(top[:, order], games.cell, games.cells),
            add_up(bottom[:, order], games.cell, games.cells),
            first,
        )

    def shuffle() -> np.ndarray:
        return shuffled_series(games, rng) if by_series else shuffled_order(games.hitter, rng)

    real = size(slice(None))
    chance = np.array([size(shuffle()) for _ in range(shuffles)])
    shares, ratios = (chance < real).mean(axis=0), real / chance.mean(axis=0)
    return {p: (float(s), float(r)) for p, s, r in zip(PARTS, shares, ratios, strict=True)}
