"""The `saber` command-line interface.

Run `uv run saber --help` to see commands. Later milestones replace the stubs.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date

from saber import __version__
from saber.config import SEASON, SEASON_END, SEASON_START, get_settings
from saber.ingest.backfill import backfill
from saber.ingest.client import FetchError, StatsApiClient


def cmd_status(_args: argparse.Namespace) -> int:
    s = get_settings()
    print(f"saber {__version__}  season {SEASON} ({SEASON_START} to {SEASON_END})")
    print(f"data dir : {s.data_dir}")
    print(f"database : {s.db_path} ({'exists' if s.db_path.exists() else 'not created yet'})")
    print("sim clock: not implemented yet (M2)")
    return 0


def cmd_backfill(args: argparse.Namespace) -> int:
    if not SEASON_START <= args.start <= args.end <= SEASON_END:
        print(
            f"error: need {SEASON_START} <= start <= end <= {SEASON_END}, "
            f"got {args.start} to {args.end}",
            file=sys.stderr,
        )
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


def _not_yet(milestone: str):
    def run(args: argparse.Namespace) -> int:
        print(f"`saber {args.command}` is not implemented yet ({milestone}).", file=sys.stderr)
        return 2

    return run


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="saber", description=__doc__)
    parser.add_argument("--version", action="version", version=f"saber {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="show settings and sim clock").set_defaults(func=cmd_status)
    fetch = sub.add_parser("backfill", help="fetch the season's raw data into the local cache")
    fetch.add_argument(
        "--start", type=date.fromisoformat, default=SEASON_START, help="first day (YYYY-MM-DD)"
    )
    fetch.add_argument(
        "--end", type=date.fromisoformat, default=SEASON_END, help="last day (YYYY-MM-DD)"
    )
    fetch.set_defaults(func=cmd_backfill)
    sub.add_parser("advance", help="load days up to a new sim date").set_defaults(
        func=_not_yet("M2")
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
