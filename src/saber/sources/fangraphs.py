"""FanGraphs season leaderboards: WAR, FIP, wOBA and wRC+. Private use only, never republished."""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Callable
from pathlib import Path

import duckdb

from saber.db import transaction
from saber.download import FetchError, FetchResult, PoliteClient, write_cache_file
from saber.raw_load import LoadError, load_csv

URL = "https://www.fangraphs.com/leaders/major-league"
EXPORT_HELP = "Export the leaderboard by hand with a FanGraphs membership instead"
STATS = {"batting": "bat", "pitching": "pit"}  # our file name -> FanGraphs' name
# robots.txt forbids asking for every row at once (pageitems=2000000000), so read it in pages.
PAGE_SIZE = 100
# The page embeds its data as JSON in this tag, with one entry per query it ran.
PAGE_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.DOTALL)
QUERY_NAME = "leaders/major-league/data"


def season_file(raw_dir: Path, season: int, table: str) -> Path:
    """Return the cache path of one leaderboard. `table` is "batting" or "pitching"."""
    return raw_dir / "fangraphs" / str(season) / f"{table}.csv"


def fetch(
    client: PoliteClient,
    raw_dir: Path,
    season: int,
    *,
    refresh: bool = False,
    log: Callable[[str], None] = print,
) -> FetchResult:
    """Download a season's batting and pitching leaderboards, one CSV row per player.

    Skips files already cached unless `refresh` is set. A file is written only once every page
    has arrived and passed its checks. Raises FetchError, without retrying, when FanGraphs
    refuses the request or sends a page with no data, such as a CAPTCHA.
    """
    result = FetchResult()
    for table, stats in STATS.items():
        path = season_file(raw_dir, season, table)
        if path.exists() and not refresh:
            result.cached += 1
            log(f"cached      {path}")
            continue
        rows = _fetch_rows(client, season, stats)
        write_cache_file(path, _to_csv(rows))
        result.downloaded += 1
        log(f"downloaded  {path}  ({len(rows):,} players)")
    return result


def load(con: duckdb.DuckDBPyConnection, raw_dir: Path, season: int) -> dict[str, int]:
    """Replace one season in both FanGraphs tables, and return the rows loaded per table.

    Needs the tables from db.create_raw_tables. Both files load in one transaction. Raises
    LoadError when a file or column is missing or a file holds another season, and duckdb.Error
    when a value doesn't fit its column.
    """
    paths = {table: season_file(raw_dir, season, table) for table in STATS}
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


def parse_page(body: bytes, query: dict[str, str | int]) -> tuple[list[dict], int]:
    """Return one page's rows and the leaderboard's total row count.

    Raises FetchError when the page has no data or answers a different query than `query`.
    """
    match = PAGE_DATA.search(body.decode("utf-8", errors="replace"))
    if match is None:
        raise FetchError(f"FanGraphs sent a page with no data; it may be blocking scripts. "
                         f"{EXPORT_HELP}")  # fmt: skip
    try:
        queries = json.loads(match[1])["props"]["pageProps"]["dehydratedState"]["queries"]
        entry = next(q for q in queries if q["queryKey"][0] == QUERY_NAME)
        answered = entry["queryKey"][1]
        rows, total = entry["state"]["data"]["data"], entry["state"]["data"]["totalCount"]
    except (ValueError, KeyError, IndexError, TypeError, StopIteration) as exc:
        raise FetchError(f"FanGraphs changed its page layout ({exc!r}). {EXPORT_HELP}") from exc
    # FanGraphs repeats the query it ran, so a setting it ignored can't go unnoticed.
    for name in ("stats", "season", "season1", "qual", "pageitems", "pagenum"):
        if str(answered.get(name)) != str(query[name]):
            raise FetchError(
                f"FanGraphs answered {name}={answered.get(name)}, not {name}={query[name]}"
            )
    return rows, total


def _to_csv(rows: list[dict]) -> bytes:
    """Keep every column as FanGraphs names it. A missing value becomes a blank."""
    columns = list(dict.fromkeys(name for row in rows for name in row))
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")
