"""Build the staging and analytics tables from the raw tables, by running the files in sql/."""

from __future__ import annotations

import duckdb

from saber.config import SQL_DIR
from saber.db import transaction

LAYERS = ("staging", "analytics")  # in build order: analytics reads staging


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
    return counts
