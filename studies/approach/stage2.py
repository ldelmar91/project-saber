"""Stage 2's two tests (PLAN.md §7): does approach explain results it hasn't seen?

- Who is good? Approach against wOBA, across hitters.
- When is he better? The change from his normal in approach, against the change in wOBA.

Approach comes from odd games and wOBA from even games, then the reverse, and the two are averaged.
No game is ever used on both sides of a comparison. That matters because approach and wOBA from the
same game share luck: a strikeout, for one, hurts both.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import duckdb
import numpy as np
import stage1
from stage1 import Games, add_up, correlation, subtract_months

NAMES = [*stage1.NAMES, "chase", "whiff"]
WOBA = NAMES.index("woba")
# What is set against wOBA. The last one is chase rate and whiff rate together.
EXPLAINERS = ["approach", "decisions", "contact", "swing", "chase", "whiff"]
TOGETHER = "chase and whiff"
PERIOD_PITCHES = 400


@dataclass
class Paired:
    """What to compare. Both arrays start with two directions: odd games explaining even ones, and
    the reverse. explainers then has a row per name in EXPLAINERS and a column per hitter or period.
    """

    explainers: np.ndarray
    woba: np.ndarray
    hitter: np.ndarray


def load(con: duckdb.DuckDBPyConnection) -> Games:
    """Stage 1's games, with chase rate and whiff rate added as two more measures."""
    games = stage1.load(con)
    table = con.execute("""
        select chases, outside_pitches, misses, swings
        from discipline order by player_id, game_date, game_id
    """).fetchnumpy()
    if len(table["swings"]) != len(games.hitter):
        raise ValueError("The games and discipline tables don't have the same games")
    extra = subtract_months(
        replace(
            games,
            top=np.array([table["chases"], table["misses"]], dtype=float),
            bottom=np.array([table["outside_pitches"], table["swings"]], dtype=float),
        )
    )
    return replace(
        games,
        top=np.concatenate([games.top, extra.top]),
        bottom=np.concatenate([games.bottom, extra.bottom]),
    )


def game_side(hitter: np.ndarray) -> np.ndarray:
    """0 for each hitter's 1st, 3rd, 5th... game and 1 for his 2nd, 4th, 6th..."""
    counts = np.bincount(hitter)
    return np.concatenate([np.arange(count) % 2 for count in counts])


def periods(hitter: np.ndarray, pitches: np.ndarray, period_pitches: int) -> np.ndarray:
    """Cut each season into periods of games in a row, each ending once it has enough pitches.

    Returns a period number for every game, or -1 for games left over at the end of a season.
    """
    period = np.full(len(hitter), -1)
    start, seen, number = 0, 0.0, 0
    for i in range(len(hitter)):
        if i > 0 and hitter[i] != hitter[i - 1]:
            start, seen = i, 0.0
        seen += pitches[i]
        if seen >= period_pitches:
            period[start : i + 1] = number
            start, seen, number = i + 1, 0.0, number + 1
    return period


def sides(values: np.ndarray, group: np.ndarray, side: np.ndarray, groups: int) -> np.ndarray:
    """Sums by measure, group and side (odd or even games)."""
    split = np.where(group >= 0, 2 * group + side, -1)
    return add_up(values, split, 2 * groups).reshape(len(values), groups, 2)


def pair(rate: np.ndarray, hitter: np.ndarray) -> Paired:
    """Set each side's approach against the other side's wOBA. Skips anything with no rate."""
    usable = np.isfinite(rate).all(axis=(0, 2))
    rows = [NAMES.index(name) for name in EXPLAINERS]
    return Paired(
        np.array([rate[rows][:, usable, side] for side in (0, 1)]),
        np.array([rate[WOBA, usable, 1 - side] for side in (0, 1)]),
        hitter[usable],
    )


def who(games: Games) -> Paired:
    """Test 1: one column per hitter, for the whole season."""
    hitters = int(games.hitter.max()) + 1
    side = game_side(games.hitter)
    top = sides(games.top, games.hitter, side, hitters)
    bottom = sides(games.bottom, games.hitter, side, hitters)
    with np.errstate(divide="ignore", invalid="ignore"):
        return pair(top / bottom, np.arange(hitters))


def when(
    games: Games, period_pitches: int = PERIOD_PITCHES, pull: float | np.ndarray = 0.0
) -> Paired:
    """Test 2: one column per period, holding the change from the hitter's normal.

    His normal is all his other games, before and after. Odd games are compared with his normal in
    odd games, and even with even, so the two sides still share no game.

    pull adds league-average play to his normal, as a multiple of a period's size. The test uses
    none. Pulling a good hitter's normal down makes every one of his periods look like a small rise,
    in approach and wOBA alike. That would let some of "who is good" into a test of "when".
    """
    hitters = int(games.hitter.max()) + 1
    side = game_side(games.hitter)
    period = periods(games.hitter, games.pitches, period_pitches)
    count = period.max() + 1
    owner = np.zeros(count, dtype=int)
    owner[period[period >= 0]] = games.hitter[period >= 0]

    now_top = sides(games.top, period, side, count)
    now_bottom = sides(games.bottom, period, side, count)
    other_top = sides(games.top, games.hitter, side, hitters)[:, owner] - now_top
    other_bottom = sides(games.bottom, games.hitter, side, hitters)[:, owner] - now_bottom
    # The league average is 0, because load() measures everything from it.
    league = pull * now_bottom.mean(axis=(1, 2), keepdims=True)
    with np.errstate(divide="ignore", invalid="ignore"):
        change = now_top / now_bottom - other_top / (other_bottom + league)
    return pair(change, owner)


def explain(paired: Paired) -> dict[str, float]:
    """Each explainer's correlation with wOBA, averaged over the two directions.

    Chase and whiff together get the best weights for these same hitters (a regression), so they
    are flattered a little. The approach score has fixed weights and gets no such help.
    """
    found = []
    for x, woba in zip(paired.explainers, paired.woba, strict=True):
        r = correlation(x, np.broadcast_to(woba, x.shape))
        chase, whiff = EXPLAINERS.index("chase"), EXPLAINERS.index("whiff")
        overlap = correlation(x[[chase]], x[[whiff]])[0]
        squared = (r[chase] ** 2 + r[whiff] ** 2 - 2 * r[chase] * r[whiff] * overlap) / (
            1 - overlap**2
        )
        found.append([*r, np.sqrt(squared)])
    return dict(zip([*EXPLAINERS, TOGETHER], np.mean(found, axis=0).tolist(), strict=True))


def intervals(paired: Paired, draws: int, rng: np.random.Generator) -> dict[str, tuple]:
    """A 95% interval for each of explain()'s answers, redrawing whole hitters at random."""
    columns = [np.nonzero(paired.hitter == hitter)[0] for hitter in np.unique(paired.hitter)]
    found = []
    for _ in range(draws):
        drawn = np.concatenate([columns[i] for i in rng.integers(0, len(columns), len(columns))])
        again = Paired(paired.explainers[:, :, drawn], paired.woba[:, drawn], paired.hitter[drawn])
        found.append(list(explain(again).values()))
    low, high = np.quantile(found, [0.025, 0.975], axis=0)
    return dict(zip([*EXPLAINERS, TOGETHER], zip(low, high, strict=True), strict=True))
