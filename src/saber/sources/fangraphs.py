"""FanGraphs season leaderboards, yearly constants and park factors.

Private use only, never republished.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import duckdb

from saber.db import transaction
from saber.download import FetchError, FetchResult, PoliteClient, write_cache_file
from saber.raw_load import LoadError, load_csv

URL = "https://www.fangraphs.com/leaders/major-league"
GUTS_URL = "https://www.fangraphs.com/tools/guts"  # the inputs behind FanGraphs' own stats
EXPORT_HELP = "Get the file by hand instead (docs/DOWNLOADS.md)"
STATS = {"batting": "bat", "pitching": "pit"}  # our file name -> FanGraphs' name
GUTS = {"constants": "cn", "park_factors": "pf"}
TABLES = (*STATS, *GUTS)
# robots.txt forbids asking for every row at once (pageitems=2000000000), so read it in pages.
PAGE_SIZE = 100
# The page embeds its data as JSON in this tag, with one entry per query it ran.
PAGE_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.DOTALL)
QUERY_NAME = "leaders/major-league/data"
GUTS_QUERY_NAME = "tools/guts/data"


def season_file(raw_dir: Path, season: int, table: str) -> Path:
    """Return the cache path of one file. `table` is one of TABLES."""
    return raw_dir / "fangraphs" / str(season) / f"{table}.csv"


def fetch(
    client: PoliteClient,
    raw_dir: Path,
    season: int,
    *,
    refresh: bool = False,
    log: Callable[[str], None] = print,
) -> FetchResult:
    """Download a season's leaderboards, constants and park factors, one CSV each.

    Skips files already cached unless `refresh` is set. A file is written only once every page
    has arrived and passed its checks. Raises FetchError, without retrying, when FanGraphs
    refuses the request or sends a page with no data, such as a CAPTCHA.
    """
    result = FetchResult()
    for table in TABLES:
        path = season_file(raw_dir, season, table)
        if path.exists() and not refresh:
            result.cached += 1
            log(f"cached      {path}")
            continue
        if table in STATS:
            rows = _fetch_rows(client, season, STATS[table])
        else:
            rows = _fetch_guts(client, season, table)
        write_cache_file(path, _to_csv(rows))
        result.downloaded += 1
        log(f"downloaded  {path}  ({len(rows):,} rows)")
    return result


def load(con: duckdb.DuckDBPyConnection, raw_dir: Path, season: int) -> dict[str, int]:
    """Replace one season in every FanGraphs table, and return the rows loaded per table.

    Needs the tables from db.create_raw_tables. All files load in one transaction. Raises
    LoadError when a file or column is missing or a file holds another season, and duckdb.Error
    when a value doesn't fit its column.
    """
    paths = {table: season_file(raw_dir, season, table) for table in TABLES}
    for path in paths.values():
        if not path.exists():
            raise LoadError(
                f"{path} is missing. Run `saber fetch --source fangraphs --season {season}` first"
            )
    with transaction(con):
        return {
            f"fangraphs_{table}": load_csv(
                con, [path], f"fangraphs_{table}", season=season, season_column="Season"
            )
            for table, path in paths.items()
        }


def load_constants(con: duckdb.DuckDBPyConnection, raw_dir: Path, season: int) -> dict[str, int]:
    """Replace one season's constants and park factors only, and return the rows loaded.

    For a season in progress, which never needs the player leaderboards. Raises as `load` does.
    """
    paths = {table: season_file(raw_dir, season, table) for table in GUTS}
    for path in paths.values():
        if not path.exists():
            raise LoadError(f"{path} is missing")
    with transaction(con):
        return {
            f"fangraphs_{table}": load_csv(
                con, [path], f"fangraphs_{table}", season=season, season_column="Season"
            )
            for table, path in paths.items()
        }


def _fetch_rows(client: PoliteClient, season: int, stats: str) -> list[dict]:
    rows: list[dict] = []
    total, page = 1, 1  # the first page gives the real total
    while (page - 1) * PAGE_SIZE < total:
        query = {
            "pos": "all", "stats": stats, "lg": "all", "type": 8, "season": season,
            "season1": season, "ind": 0, "qual": 0, "pageitems": PAGE_SIZE, "pagenum": page,
        }  # fmt: skip
        # Accept any body here: retrying a page that has no data would only press a site that
        # may be blocking us. parse_page raises instead.
        page_rows, total = parse_page(client.get_checked(URL, lambda _: None, query), query)
        rows += page_rows
        page += 1
    # A player can move between pages if the leaderboard changes while we read it.
    players = {row["playerid"] for row in rows}
    if not rows or len(rows) != total or len(players) != total:
        raise FetchError(
            f"FanGraphs {season} {stats}: expected {total} players, got {len(rows)} rows "
            f"for {len(players)} players"
        )
    return rows


def _fetch_guts(client: PoliteClient, season: int, table: str) -> list[dict]:
    """Return one season's constants (one row) or park factors (one row per team)."""
    query: dict[str, str | int] = {"type": GUTS[table]}
    if table == "park_factors":
        query |= {"season": season, "teamid": 0}  # 0 is every team
    # As in _fetch_rows, any body is accepted here so a page with no data isn't retried.
    body = client.get_checked(GUTS_URL, lambda _: None, query)
    answered, data = _page_query(body, GUTS_QUERY_NAME)
    _check_answer(answered, query)
    try:
        # The constants page always lists every season.
        rows = [row for row in data if row["Season"] == season]
        keys = {row["Team"] if table == "park_factors" else row["Season"] for row in rows}
    except (KeyError, TypeError) as exc:
        raise _layout_error(exc) from exc
    if not rows or len(keys) != len(rows):
        raise FetchError(f"FanGraphs {season} {table}: got {len(rows)} rows for {len(keys)} keys")
    return rows


def parse_page(body: bytes, query: dict[str, str | int]) -> tuple[list[dict], int]:
    """Return one page's rows and the leaderboard's total row count.

    Raises FetchError when the page has no data or answers a different query than `query`.
    """
    answered, data = _page_query(body, QUERY_NAME)
    try:
        rows, total = data["data"], data["totalCount"]
    except (KeyError, TypeError) as exc:
        raise _layout_error(exc) from exc
    names = ("stats", "season", "season1", "qual", "pageitems", "pagenum")
    _check_answer(answered, {name: query[name] for name in names})
    return rows, total


def _page_query(body: bytes, name: str) -> tuple[dict, Any]:
    """Return the settings and the data of the query called `name` that a page embeds."""
    match = PAGE_DATA.search(body.decode("utf-8", errors="replace"))
    if match is None:
        raise FetchError(f"FanGraphs sent a page with no data; it may be blocking scripts. "
                         f"{EXPORT_HELP}")  # fmt: skip
    try:
        queries = json.loads(match[1])["props"]["pageProps"]["dehydratedState"]["queries"]
        entry = next(q for q in queries if q["queryKey"][0] == name)
        return entry["queryKey"][1], entry["state"]["data"]
    except (ValueError, KeyError, IndexError, TypeError, StopIteration) as exc:
        raise _layout_error(exc) from exc


def _check_answer(answered: dict, asked: dict[str, str | int]) -> None:
    """FanGraphs repeats the query it ran, so a setting it ignored can't go unnoticed."""
    for name, value in asked.items():
        if str(answered.get(name)) != str(value):
            raise FetchError(f"FanGraphs answered {name}={answered.get(name)}, not {name}={value}")


def _layout_error(exc: Exception) -> FetchError:
    return FetchError(f"FanGraphs changed its page layout ({exc!r}). {EXPORT_HELP}")


def _to_csv(rows: list[dict]) -> bytes:
    """Keep every column as FanGraphs names it. A missing value becomes a blank."""
    columns = list(dict.fromkeys(name for row in rows for name in row))
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")
