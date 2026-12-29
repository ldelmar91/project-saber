"""Build the staging and analytics tables from the raw tables, by running the files in sql/."""

from __future__ import annotations

import duckdb

from saber.config import SQL_DIR
from saber.db import transaction

LAYERS = ("staging", "analytics")  # in build order: analytics reads staging


# Tables whose models were removed. A database built before then still has them, and the agent can
# read all of analytics, so each rebuild drops them.
RETIRED = (
    "analytics.fct_advanced_batting_season",
    "analytics.fct_advanced_pitching_season",
)


def run_transforms(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Rebuild every staging and analytics table, and return the rows in each.

    Runs sql/<layer>/NN_<model>.sql in filename order; each file creates <layer>.<model>. It all
    happens in one transaction, so an error leaves the old tables in place. Needs the raw tables.
    """
    counts = {}
    with transaction(con):
        for layer in LAYERS:
            con.execute(f"create schema if not exists {layer}")
            for path in sorted((SQL_DIR / layer).glob("*.sql")):
                con.execute(path.read_text(encoding="utf-8"))
                table = f"{layer}.{path.stem.split('_', 1)[1]}"
                counts[table] = con.execute(f"select count(*) from {table}").fetchone()[0]
        for table in RETIRED:
            con.execute(f"drop table if exists {table}")
    return counts


def unmatched_games(con: duckdb.DuckDBPyConnection) -> list[tuple[int, str, int]]:
    """Return (season, reason, rows) for games left out of staging.game_crosswalk.

    Covers only seasons whose MLB schedule is loaded. Run it after run_transforms.
    """
    return con.execute("""
        select season, match_status, count(*)
        from staging.game_matches
        where match_status <> 'matched'
            and season in (select season from raw.mlb_schedule_games)
        group by season, match_status
        order by season, match_status
    """).fetchall()
