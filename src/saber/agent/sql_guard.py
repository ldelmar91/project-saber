"""Tier 2: run the agent's own SQL safely (CLAUDE.md hard rule 7, design doc section 9).

Four layers, each enough on its own for the case it covers:
1. The connection is read-only, with external access off and its configuration locked, so no
   query can read files (such as .env), attach databases or turn those settings back on.
2. DuckDB's own parser must find exactly one statement, and it must be a SELECT.
3. Every table the query reads must be in the analytics schema, named as `analytics.<table>`,
   or be one of the query's own CTEs. Table functions (read_csv, query, range...) are refused.
4. At most MAX_ROWS rows come back, and a query still running after TIMEOUT_SECONDS is stopped.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

MAX_ROWS = 200
TIMEOUT_SECONDS = 10.0
ALLOWED_SCHEMA = "analytics"
# DuckDB parses DESCRIBE, SHOW and SUMMARIZE as SELECTs over these, and they can reveal tables
# outside analytics (SHOW TABLES names none, so the table check alone would miss it).
REFUSED_REFERENCES = {"SHOW_REF", "COLUMN_DATA", "DELIM_GET", "BOUND_TABLE_REF"}

LOCKED_CONFIG = {
    "enable_external_access": False,
    "autoload_known_extensions": False,
    "autoinstall_known_extensions": False,
    "allow_community_extensions": False,
    "memory_limit": "2GB",
    "lock_configuration": True,
}


class QueryRejected(ValueError):
    """The query breaks a rule; the message says which, in words the agent can act on."""


@dataclass
class QueryResult:
    """The rows of an accepted query, as JSON-safe values."""

    sql: str
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool = False
    tables: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        """The result as the agent sees it."""
        result: dict[str, Any] = {"columns": self.columns, "rows": self.rows}
        result["row_count"] = len(self.rows)
        if self.truncated:
            result["note"] = (
                f"Only the first {MAX_ROWS} rows are shown. Aggregate in SQL instead of "
                "fetching rows to count them."
            )
        return result


@contextmanager
def connect_readonly(db_path: Path | str) -> Iterator[duckdb.DuckDBPyConnection]:
    """Open the warehouse read-only, unable to reach files or change its own settings."""
    con = duckdb.connect(str(db_path), read_only=True, config=LOCKED_CONFIG)
    try:
        yield con
    finally:
        con.close()


def check_query(con: duckdb.DuckDBPyConnection, query: str) -> tuple[str, list[str]]:
    """Return the single SELECT statement in `query` and the analytics tables it reads.

    Raises QueryRejected when the query is not one SELECT on analytics tables only.
    """
    try:
        statements = duckdb.extract_statements(query)
    except duckdb.Error as error:
        raise QueryRejected(f"The SQL doesn't parse: {first_line(error)}") from error
    if len(statements) != 1:
        raise QueryRejected(f"Send exactly one statement; this has {len(statements)}.")
    statement = statements[0]
    if statement.type != duckdb.StatementType.SELECT:
        raise QueryRejected(f"Only SELECT queries are allowed, not {statement.type.name}.")
    sql = statement.query.strip().rstrip(";").strip()

    tree = json.loads(con.execute("select json_serialize_sql(?)", [sql]).fetchone()[0])
    if tree.get("error"):
        raise QueryRejected(f"The SQL can't be checked: {tree.get('error_message')}")
    tables = table_references(tree)
    return sql, sorted(tables)


def table_references(tree: dict[str, Any]) -> set[str]:
    """Every `analytics.<table>` a parsed query reads; raise QueryRejected for anything else."""
    cte_names: set[str] = set()
    references: list[dict[str, Any]] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") in REFUSED_REFERENCES:
                raise QueryRejected(
                    "DESCRIBE, SHOW and SUMMARIZE are not allowed; context/schema.md lists "
                    "every table and column."
                )
            if "cte_map" in node and isinstance(node["cte_map"], dict):
                cte_names.update(entry["key"].lower() for entry in node["cte_map"].get("map", []))
            if node.get("type") in {"BASE_TABLE", "TABLE_FUNCTION"} and (
                "table_name" in node or "function" in node
            ):
                references.append(node)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(tree)
    tables: set[str] = set()
    for ref in references:
        if ref["type"] == "TABLE_FUNCTION":
            name = ref["function"].get("function_name", "?")
            raise QueryRejected(
                f"Table functions such as {name}() are not allowed; read analytics tables only."
            )
        catalog = ref.get("catalog_name", "")
        schema = ref.get("schema_name", "")
        table = ref.get("table_name", "")
        if not catalog and not schema and table.lower() in cte_names:
            continue
        if catalog or schema.lower() != ALLOWED_SCHEMA:
            shown = ".".join(part for part in (catalog, schema, table) if part)
            raise QueryRejected(
                f"Only analytics tables can be read, named as analytics.<table>; "
                f"{shown!r} is not one."
            )
        tables.add(f"{ALLOWED_SCHEMA}.{table.lower()}")
    return tables


def run_sql(con: duckdb.DuckDBPyConnection, query: str) -> QueryResult:
    """Check and run one agent query; at most MAX_ROWS rows, stopped after TIMEOUT_SECONDS.

    `con` must come from connect_readonly. Raises QueryRejected for a query that breaks a rule,
    fails or runs too long.
    """
    sql, tables = check_query(con, query)
    limited = f"select * from (\n{sql}\n) limit {MAX_ROWS + 1}"
    timer = threading.Timer(TIMEOUT_SECONDS, con.interrupt)
    timer.start()
    try:
        cursor = con.execute(limited)
        columns = [column[0] for column in cursor.description]
        rows = cursor.fetchall()
    except duckdb.InterruptException as error:
        raise QueryRejected(
            f"The query ran longer than {TIMEOUT_SECONDS:.0f} seconds and was stopped. "
            "Filter earlier or aggregate more."
        ) from error
    except duckdb.Error as error:
        raise QueryRejected(f"The query failed: {first_line(error)}") from error
    finally:
        timer.cancel()
    truncated = len(rows) > MAX_ROWS
    safe_rows = [[json_safe(value) for value in row] for row in rows[:MAX_ROWS]]
    return QueryResult(sql=sql, columns=columns, rows=safe_rows, truncated=truncated, tables=tables)


def json_safe(value: Any) -> Any:
    """A value the agent can read as JSON: dates as ISO text, decimals as floats."""
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, list | tuple):
        return [json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    return value


def first_line(error: Exception) -> str:
    """An error's first line, which says what went wrong without DuckDB's caret diagram."""
    return str(error).strip().splitlines()[0]
