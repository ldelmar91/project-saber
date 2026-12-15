"""Load one CSV file into its raw table. Shared by every source that arrives as CSV."""

from __future__ import annotations

import csv
from pathlib import Path

import duckdb


class LoadError(RuntimeError):
    """The cached files can't be loaded as they are; the database is unchanged."""


def load_csv(
    con: duckdb.DuckDBPyConnection,
    path: Path,
    table: str,
    *,
    season: int | None = None,
    season_column: str | None = None,
    date_format: str | None = None,
) -> int:
    """Replace one season in raw.<table> with the rows of a CSV file, and return the row count.

    With `season_column`, only the file's rows for that season are loaded. Without it, the file
    is taken to hold that one season. With no `season`, the whole table is replaced. Dates are
    read as ISO dates unless `date_format` is given.

    Run it inside db.transaction, so an error leaves the old rows in place. Raises LoadError when
    a column is missing or no rows match, and duckdb.Error when a value doesn't fit its column.
    """
    header = _header(path)
    values, missing = [], []
    columns = table_columns(con, table)
    for name, kind in columns.items():
        if name == "season" and season_column is None:
            values.append(str(int(season)))
            continue
        source = season_column if name == "season" else name
        if source not in header:
            missing.append(source)
        elif kind == "DATE" and date_format:
            values.append(f"cast(strptime(\"{source}\", '{date_format}') as date)")
        else:
            values.append(f'cast("{source}" as {kind})')
    if missing:
        raise LoadError(f"{path.name} is missing column {', '.join(missing)}")

    names = ", ".join(f'"{name}"' for name in columns)
    table_filter, params = ("", []) if season is None else ("where season = ?", [season])
    file_filter, file_params = (
        (f'where cast("{season_column}" as integer) = ?', [season]) if season_column else ("", [])
    )
    con.execute(f"delete from raw.{table} {table_filter}", params)
    # Read everything as text, then cast to the table's types, so a bad value raises an error
    # instead of changing the type DuckDB would have guessed. Blanks are read as null.
    con.execute(
        f"insert into raw.{table} ({names}) "
        f"select {', '.join(values)} from read_csv(?, header = true, all_varchar = true) "
        f"{file_filter}",
        [str(path), *file_params],
    )
    count = con.execute(f"select count(*) from raw.{table} {table_filter}", params).fetchone()[0]
    if not count:
        raise LoadError(f"{path.name} has no {f'{season} ' if season else ''}rows")
    return count


def table_columns(con: duckdb.DuckDBPyConnection, table: str) -> dict[str, str]:
    """Map each column filled from the file to its type. Names starting with _ are our own."""
    rows = con.execute(
        "select column_name, data_type from information_schema.columns "
        "where table_schema = 'raw' and table_name = ? order by ordinal_position",
        [table],
    ).fetchall()
    return {name: kind for name, kind in rows if not name.startswith("_")}


def _header(path: Path) -> list[str]:
    # utf-8-sig drops the byte order mark that some Lahman files start with.
    with path.open(encoding="utf-8-sig", newline="") as file:
        return next(csv.reader(file), [])
