"""Run one read-only SELECT from a .sql file against the project database and print the rows.

Usage: uv run --no-sync python .claude/skills/tutor/query.py tutor-notes/<name>.sql
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb

from saber.config import get_settings

MAX_ROWS = 50
MAX_CELL = 60


def run_select(db_path: Path, sql: str) -> tuple[list[str], list[tuple]]:
    """Column names and up to MAX_ROWS + 1 rows. Raises ValueError unless sql is one SELECT."""
    # read_only protects the database; the other settings stop SQL from touching other files.
    config = {"enable_external_access": "false", "lock_configuration": "true"}
    with duckdb.connect(str(db_path), read_only=True, config=config) as con:
        statements = con.extract_statements(sql)
        if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
            raise ValueError("the file must hold exactly one SELECT statement")
        result = con.execute(statements[0])
        return [col[0] for col in result.description], result.fetchmany(MAX_ROWS + 1)


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")  # player names have accents; Windows may not
    db_path = get_settings().db_path
    if not db_path.exists():
        print(f"error: no database at {db_path} yet", file=sys.stderr)
        return 1
    try:
        columns, rows = run_select(db_path, Path(argv[0]).read_text(encoding="utf-8"))
    except (OSError, ValueError, duckdb.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(" | ".join(columns))
    for row in rows[:MAX_ROWS]:
        print(" | ".join(str(value)[:MAX_CELL] for value in row))
    more = len(rows) > MAX_ROWS
    print(f"({MAX_ROWS} rows shown, more exist)" if more else f"({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
