"""Load CSV files into their raw table. Shared by every source that arrives as CSV."""

from __future__ import annotations

import csv
from collections.abc import Mapping, Sequence
from pathlib import Path

import duckdb


class LoadError(RuntimeError):
    """The cached files can't be loaded as they are; the database is unchanged."""


# Stated in full because DuckDB otherwise guesses from a sample of rows. It once guessed "no
# quotes" from the first of several files and shifted the columns of quoted rows in later ones.
CSV_OPTIONS = """header = true, all_varchar = true, delim = ',', quote = '"', escape = '"'"""


def load_csv(
    con: duckdb.DuckDBPyConnection,
    paths: Sequence[Path],
    table: str,
    *,
    season: int | None = None,
    season_column: str | None = None,
    date_format: str | None = None,
    computed: Mapping[str, str] | None = None,
    only: tuple[str, Sequence[int]] | None = None,
) -> int:
    """Replace one season in raw.<table> with the rows of CSV files, and return the row count.

    Most tables come from one file. Several files must have the same header.

    With `season_column`, only the rows for that season are loaded. Without it, the files
    are taken to hold that one season. With no `season`, the whole table is replaced. Dates are
    read as ISO dates unless `date_format` is given. `computed` gives the SQL for a column the
    files don't have; it can use `filename`, the path of the row's file.

    `only` narrows the replacement to rows whose column has one of the values, such as
    ("game_pk", [1, 2]). The season's other rows stay, and finding no rows is not an error.

    Run it inside db.transaction, so an error leaves the old rows in place. Raises LoadError when
    a column is missing or no rows match, and duckdb.Error when a value doesn't fit its column.
    """
    first = paths[0]
    header = _header(first)
    for path in paths[1:]:
        if _header(path) != header:
            raise LoadError(f"{path.name} has different columns from {first.name}")
    values, missing = [], []
    columns = table_columns(con, table)
    computed = computed or {}
    for name, kind in columns.items():
        if name in computed:
            values.append(computed[name])
            continue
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
        raise LoadError(f"{first.name} is missing column {', '.join(missing)}")

    names = ", ".join(f'"{name}"' for name in columns)
    table_filter, params = ("", []) if season is None else ("where season = ?", [season])
    file_filter, file_params = (
        (f'where cast("{season_column}" as integer) = ?', [season]) if season_column else ("", [])
    )
    if only:
        column, wanted = only
        match = f'"{column}" in (select unnest(?::integer[]))'
        table_filter, params = f"{table_filter} and {match}", [*params, list(wanted)]
        file_filter += (" and " if file_filter else "where ") + match.replace(
            f'"{column}"', f'cast("{column}" as integer)'
        )
        file_params.append(list(wanted))
    if season is None:
        _recreate(con, table)
    else:
        con.execute(f"delete from raw.{table} {table_filter}", params)
    # Read everything as text, then cast to the table's types, so a bad value raises an error
    # instead of changing the type DuckDB would have guessed. Blanks are read as null.
    con.execute(
        f"insert into raw.{table} ({names}) "
        f"select {', '.join(values)} from read_csv(?, {CSV_OPTIONS}, filename = true) "
        f"{file_filter}",
        [[str(path) for path in paths], *file_params],
    )
    count = con.execute(f"select count(*) from raw.{table} {table_filter}", params).fetchone()[0]
    if not count and not only:
        raise LoadError(f"{first.name} has no {f'{season} ' if season else ''}rows")
    return count


def _recreate(con: duckdb.DuckDBPyConnection, table: str) -> None:
    """Empty a table by dropping and creating it again, which a rollback also undoes.

    Deleting every row and inserting the same primary keys in one transaction is very slow in
    DuckDB: 77 seconds to commit the Chadwick Register, against 5 seconds for a whole load here.
    """
    query = "select sql from duckdb_tables() where schema_name = 'raw' and table_name = ?"
    definition = con.execute(query, [table]).fetchone()[0]
    con.execute(f"drop table raw.{table}")
    con.execute(definition)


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
