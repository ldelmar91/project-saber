"""Open the held-back hitters, once, and run Stage 1's checks on them (PLAN.md §6).

    uv run python studies/approach/run_held_back.py

Stage 1 is the only stage that passed, so it is the only one run here. The checks are the same code
that ran on the building half. Averages still come from everyone except the held-back hitters.

Scores go to data/studies/approach/held_back.duckdb, which is private. If that file is there, the
hitters have already been opened and this stops.
"""

from __future__ import annotations

import duckdb
import run_stage1
from score import build_scores
from stage1 import load

from saber.config import get_settings


def main() -> None:
    settings = get_settings()
    folder = settings.data_dir / "studies" / "approach"
    path = folder / "held_back.duckdb"
    if path.exists():
        raise SystemExit(f"{path} exists: the held-back hitters have already been opened.")
    with duckdb.connect(str(path)) as con:
        con.execute(f"attach '{settings.db_path.as_posix()}' as warehouse (read_only)")
        con.execute(
            "create table hitters as select player_id, half from read_csv(?)",
            [str(folder / "split.csv")],
        )
        build_scores(con, scored_half="held_back")
        run_stage1.report(load(con))


if __name__ == "__main__":
    main()
