"""Score each building hitter's decisions, contact and swing in every game (PLAN.md §4).

    uv run python studies/approach/score.py

Reads the warehouse (read-only) and data/studies/approach/split.csv, and rebuilds the tables in
data/studies/approach/approach.duckdb, which is private. Prints counts and averages over all
hitters together, never one hitter's score.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from saber.config import SEASON, get_settings

SQL_DIR = Path(__file__).parent / "sql"


def build_scores(
    con: duckdb.DuckDBPyConnection, season: int = SEASON, scored_half: str = "building"
) -> None:
    """Build game_scores, games and discipline.

    `con` needs a hitters table, and the warehouse attached as `warehouse`.

    Leave scored_half alone until the end of the study: 'held_back' opens the held-back hitters.
    """
    con.execute(
        (SQL_DIR / "02_pitches.sql").read_text(encoding="utf-8"),
        {"season": season, "scored_half": scored_half},
    )
    for name in ("03_averages.sql", "04_game_scores.sql", "05_games.sql", "06_discipline.sql"):
        con.execute((SQL_DIR / name).read_text(encoding="utf-8"))
    unscored = con.execute("select sum(unscored_pitches) from game_scores").fetchall()[0][0]
    if unscored != 0:
        raise ValueError(f"Pitches without a score: {unscored}")


def main() -> None:
    settings = get_settings()
    folder = settings.data_dir / "studies" / "approach"
    with duckdb.connect(str(folder / "approach.duckdb")) as con:
        con.execute(f"attach '{settings.db_path.as_posix()}' as warehouse (read_only)")
        con.execute(
            "create or replace table hitters as select player_id, half from read_csv(?)",
            [str(folder / "split.csv")],
        )
        build_scores(con)
        print(
            con.sql("""
                select
                    count(distinct player_id) as hitters,
                    count(*) as hitter_games,
                    sum(pitches)::integer as pitches,
                    sum(swings)::integer as swings,
                    sum(tracked_swings)::integer as tracked_swings
                from game_scores
            """)
        )


if __name__ == "__main__":
    main()
