"""The `saber` command-line interface.

Run `uv run saber --help` to see commands. Later milestones replace the stubs.
"""

from __future__ import annotations

import argparse
import sys

from saber import __version__
from saber.config import SEASON, SEASON_END, SEASON_START, get_settings


def cmd_status(_args: argparse.Namespace) -> int:
    s = get_settings()
    print(f"saber {__version__}  season {SEASON} ({SEASON_START} to {SEASON_END})")
    print(f"data dir : {s.data_dir}")
    print(f"database : {s.db_path} ({'exists' if s.db_path.exists() else 'not created yet'})")
    print("sim clock: not implemented yet (M2)")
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
    sub.add_parser(
        "backfill", help="fetch the season's raw data into the local cache"
    ).set_defaults(func=_not_yet("M1"))
    sub.add_parser("advance", help="load days up to a new sim date").set_defaults(
        func=_not_yet("M2")
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
