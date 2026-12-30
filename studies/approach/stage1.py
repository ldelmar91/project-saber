"""Stage 1's three checks (PLAN.md §7): is approach measured well, is it stable, does it move?

These are the tests themselves. dry_run.py tries them on shuffled games first. They run on the real
order of games once, after the owner has seen the dry run.
"""

from __future__ import annotations

from dataclasses import dataclass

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
    )
    return subtract_months(games)


def subtract_months(games: Games) -> Games:
    """Measure every game from its month's average, so warm weather isn't improvement."""
    top = games.top.copy()
    for month in np.unique(games.month):
        here = games.month == month
        average = games.top[:, here].sum(axis=1) / games.bottom[:, here].sum(axis=1)
        top[:, here] -= average[:, None] * games.bottom[:, here]
    return Games(games.hitter, games.month, games.pitches, top, games.bottom)


def add_up(values: np.ndarray, group: np.ndarray, groups: int) -> np.ndarray:
    """Sum each row of values by group. Games with group -1 are left out."""
    used = group >= 0
    return np.array([np.bincount(group[used], row[used], minlength=groups) for row in values])


def half_groups(hitter: np.ndarray, pitches: np.ndarray) -> np.ndarray:
    """Cut each season into stretches of odd and even games, with 400 pitches or more in each.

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
        if min(seen) >= HALF_PITCHES:
            group[start : i + 1] = 2 * stretch + np.arange(i + 1 - start) % 2
            stretch += 1
            start, seen = i + 1, [0.0, 0.0]
    return group


def correlation(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The correlation of each row of a with the same row of b."""
    a = a - a.mean(axis=1, keepdims=True)
    b = b - b.mean(axis=1, keepdims=True)
    return (a * b).sum(axis=1) / np.sqrt((a**2).sum(axis=1) * (b**2).sum(axis=1))


def measured_well(games: Games) -> dict[str, float]:
    """Check 1: each measure in odd games against the same hitter's even games."""
    group = half_groups(games.hitter, games.pitches)
    groups = group.max() + 1
    rate = add_up(games.top, group, groups) / add_up(games.bottom, group, groups)
    return dict(zip(NAMES, correlation(rate[:, ::2], rate[:, 1::2]), strict=True))


def month_pairs(games: Games) -> np.ndarray:
    """The first cell of every pair of neighboring months with 200 or more pitches in both."""
    pitches = np.bincount(games.cell, games.pitches, minlength=games.cells)
    enough = (pitches >= MONTH_PITCHES).reshape(-1, len(MONTHS))
    rows, months = np.nonzero(enough[:, :-1] & enough[:, 1:])
    return rows * len(MONTHS) + months


def stable(games: Games) -> dict[str, float]:
    """Check 2: each measure in one month against the same hitter's next month."""
    first = month_pairs(games)
    top = add_up(games.top, games.cell, games.cells)
    bottom = add_up(games.bottom, games.cell, games.cells)
    before = top[:, first] / bottom[:, first]
    after = top[:, first + 1] / bottom[:, first + 1]
    return dict(zip(NAMES, correlation(before, after), strict=True))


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


def moves(games: Games, shuffles: int, rng: np.random.Generator) -> dict[str, float]:
    """Check 3: the share of shuffled seasons whose months change less than the real ones.

    Above 0.95 means the part moves more than chance alone explains.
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

    real = size(slice(None))
    smaller = sum(size(shuffled_order(games.hitter, rng)) < real for _ in range(shuffles))
    return dict(zip(PARTS, smaller / shuffles, strict=True))
