"""The `saber` command-line interface.

Run `uv run saber --help` to see commands.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import duckdb

from saber import __version__
from saber.config import SEASON, SEASON_END, SEASON_GAMES, SEASON_START, get_settings
from saber.db import connect, create_raw_tables
from saber.download import FetchError, FetchResult, PoliteClient, fetch_files
from saber.ingest.backfill import backfill
from saber.ingest.client import StatsApiClient
from saber.ingest.verify import verify
from saber.raw_load import LoadError
from saber.size_report import format_report, measure
from saber.sources import chadwick, fangraphs, lahman, mlb_schedule, retrosheet, savant
from saber.transform import run_transforms, unmatched_games

MAX_PROBLEMS_SHOWN = 20
LOADERS = {
    "lahman": lahman.load,
    "retrosheet": retrosheet.load,
    "chadwick": chadwick.load,
    "fangraphs": fangraphs.load,
    "mlb_schedule": mlb_schedule.load,  # game IDs only
    "savant": savant.load,
}
# The two sites that might block scripts are last, so a block doesn't stop the other downloads.
FETCH_SOURCES = ("retrosheet", "chadwick", "fangraphs", "savant")


def cmd_status(_args: argparse.Namespace) -> int:
    s = get_settings()
    print(f"saber {__version__}  season {SEASON} ({SEASON_START} to {SEASON_END})")
    print(f"data dir : {s.data_dir}")
    print(f"database : {s.db_path} ({'exists' if s.db_path.exists() else 'not created yet'})")
    return 0


def _fetch_source(
    client: PoliteClient, source: str, raw_dir: Path, args: argparse.Namespace
) -> FetchResult:
    if source == "fangraphs":
        return fangraphs.fetch(client, raw_dir, args.season, refresh=args.refresh)
    if source == "savant":
        return savant.fetch(client, raw_dir, args.season, refresh=args.refresh)
    if source == "retrosheet":
        files = [retrosheet.season_zip(raw_dir, args.season)]
    else:
        files = chadwick.people_files(raw_dir)
    return fetch_files(client, files, refresh=args.refresh)


def cmd_fetch(args: argparse.Namespace) -> int:
    raw_dir = get_settings().raw_dir
    results = []
    try:
        with PoliteClient() as client:
            for source in [args.source] if args.source else FETCH_SOURCES:
                results.append(_fetch_source(client, source, raw_dir, args))
    except FetchError as exc:
        print(f"error: {exc}\nCached files are kept; rerun to resume.", file=sys.stderr)
        return 1
    downloaded, cached = sum(r.downloaded for r in results), sum(r.cached for r in results)
    print(f"done: {downloaded} files downloaded, {cached} already cached")
    return 0


def _open_database(db_path: Path) -> duckdb.DuckDBPyConnection | None:
    """Open the database for writing, or print an error and return None."""
    try:
        return connect(db_path)
    except duckdb.IOException as exc:  # usually open in another program
        print(f"error: can't open the database. {exc}", file=sys.stderr)
        return None


def _transform(con: duckdb.DuckDBPyConnection) -> int:
    try:
        counts = run_transforms(con)
    except duckdb.Error as exc:
        print(f"error: {exc}\nNo staging or analytics tables were changed.", file=sys.stderr)
        return 1
    for table, rows in counts.items():
        print(f"built   {table}  {rows:,} rows")
    for season, status, rows in unmatched_games(con):
        print(f"warning: {season} games left out of the crosswalk: {rows:,} {status}")
    return 0


def cmd_load(args: argparse.Namespace) -> int:
    s = get_settings()
    con = _open_database(s.db_path)
    if con is None:
        return 1
    with con:
        create_raw_tables(con)
        for source in [args.source] if args.source else LOADERS:
            if not args.source and source == "mlb_schedule":
                # Only Savant needs it and `fetch` doesn't download it, so carry on without it.
                if not mlb_schedule.cached_days(s.raw_dir, args.season):
                    print("warning: no cached MLB schedule, so game_pk can't be matched")
                    continue
            try:
                counts = LOADERS[source](con, s.raw_dir, args.season)
            except (LoadError, duckdb.Error) as exc:
                print(f"error: {exc}\nNo {source} rows were changed.", file=sys.stderr)
                return 1
            for table, rows in counts.items():
                print(f"loaded  raw.{table}  {rows:,} rows")
        return _transform(con)


def cmd_transform(_args: argparse.Namespace) -> int:
    db_path = get_settings().db_path
    if not db_path.exists():
        print(f"error: {db_path} does not exist. Run `saber load` first", file=sys.stderr)
        return 1
    con = _open_database(db_path)
    if con is None:
        return 1
    with con:
        return _transform(con)


def cmd_size(args: argparse.Namespace) -> int:
    print("Measuring in a temporary database; this takes about as long as a full load.\n")
    try:
        steps = measure(get_settings().raw_dir, args.season, LOADERS)
    except (LoadError, duckdb.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(format_report(steps))
    return 0


def dashboard_env() -> dict[str, str]:
    """This environment, with the folder that holds the saber package first on PYTHONPATH.

    Streamlit reloads a changed module only when its file is in the page's own folder
    (src/saber/app/) or on PYTHONPATH. Without this, a running server keeps the saber.metrics it
    started with while it reloads the page, and the new page calls the old functions.
    """
    env = dict(os.environ)
    package_root = str(Path(__file__).resolve().parent.parent)
    env["PYTHONPATH"] = os.pathsep.join(p for p in (package_root, env.get("PYTHONPATH")) if p)
    return env


def cmd_dashboard(args: argparse.Namespace) -> int:
    db_path = get_settings().db_path
    if not db_path.exists():
        print(f"error: {db_path} does not exist. Run `saber load` first", file=sys.stderr)
        return 1
    app = Path(__file__).parent / "app" / "dashboard.py"
    command = [sys.executable, "-m", "streamlit", "run", str(app), "--server.port", str(args.port)]
    if args.no_browser:
        command += ["--server.headless", "true"]
    print(f"Starting the dashboard at http://localhost:{args.port} (Ctrl+C to stop)")
    try:
        return subprocess.run(command, check=False, env=dashboard_env()).returncode
    except KeyboardInterrupt:
        return 0


def _valid_range(args: argparse.Namespace) -> bool:
    if SEASON_START <= args.start <= args.end <= SEASON_END:
        return True
    print(
        f"error: need {SEASON_START} <= start <= end <= {SEASON_END}, "
        f"got {args.start} to {args.end}",
        file=sys.stderr,
    )
    return False


def cmd_backfill(args: argparse.Namespace) -> int:
    if not _valid_range(args):
        return 2
    try:
        with StatsApiClient() as client:
            r = backfill(client, get_settings().raw_dir, args.start, args.end)
    except FetchError as exc:
        print(f"error: {exc}\nCached files are kept; rerun to resume.", file=sys.stderr)
        return 1
    print(
        f"done: {r.days} days, {r.games} final games, "
        f"{r.downloaded} files downloaded, {r.cached} already cached"
    )
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    if not _valid_range(args):
        return 2
    full_season = (args.start, args.end) == (SEASON_START, SEASON_END)
    r = verify(get_settings().raw_dir, args.start, args.end, SEASON_GAMES if full_season else None)
    for problem in r.problems[:MAX_PROBLEMS_SHOWN]:
        print(f"  {problem}")
    if len(r.problems) > MAX_PROBLEMS_SHOWN:
        print(f"  ... and {len(r.problems) - MAX_PROBLEMS_SHOWN} more")
    print(f"checked {r.days} days, {r.games} final games: {len(r.problems)} problems")
    return 1 if r.problems else 0


def _add_range(parser: argparse.ArgumentParser) -> None:
    for flag, default, text in (
        ("--start", SEASON_START, "first day (YYYY-MM-DD, default: season start)"),
        ("--end", SEASON_END, "last day (YYYY-MM-DD, default: season end)"),
    ):
        parser.add_argument(flag, type=date.fromisoformat, default=default, help=text)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="saber", description=__doc__)
    parser.add_argument("--version", action="version", version=f"saber {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="show settings and paths").set_defaults(func=cmd_status)
    fetch = sub.add_parser(
        "fetch", help="download Retrosheet, Chadwick, FanGraphs and Savant files"
    )
    fetch.add_argument("--source", choices=FETCH_SOURCES, help="fetch one source (default: all)")
    fetch.add_argument("--season", type=int, default=SEASON, help=f"default: {SEASON}")
    fetch.add_argument(
        "--refresh", action="store_true", help="download again and replace cached files"
    )
    fetch.set_defaults(func=cmd_fetch)
    load = sub.add_parser("load", help="load cached files, then run transform")
    load.add_argument("--source", choices=LOADERS, help="load one source (default: all)")
    load.add_argument("--season", type=int, default=SEASON, help=f"default: {SEASON}")
    load.set_defaults(func=cmd_load)
    sub.add_parser(
        "transform", help="rebuild the staging and analytics tables from the raw tables"
    ).set_defaults(func=cmd_transform)
    size = sub.add_parser(
        "size", help="measure each source's download size, load time, rows and database size"
    )
    size.add_argument("--season", type=int, default=SEASON, help=f"default: {SEASON}")
    size.set_defaults(func=cmd_size)
    board = sub.add_parser("dashboard", help="open the standings and leaders dashboard")
    board.add_argument("--port", type=int, default=8501, help="default: 8501")
    board.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    board.set_defaults(func=cmd_dashboard)
    old_fetch = sub.add_parser("backfill", help="fetch MLB Stats API games (not used for now)")
    _add_range(old_fetch)
    old_fetch.set_defaults(func=cmd_backfill)
    check = sub.add_parser("verify", help="check cached MLB Stats API games (not used for now)")
    _add_range(check)
    check.set_defaults(func=cmd_verify)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
