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
from typing import Any

import duckdb

from saber import __version__
from saber.config import SEASON, SEASON_END, SEASON_START, SEASON_WINDOWS, get_settings
from saber.db import connect, create_raw_tables
from saber.download import FetchError, FetchResult, PoliteClient, fetch_files
from saber.ingest import in_season, rehearsal
from saber.ingest.backfill import backfill
from saber.ingest.client import StatsApiClient
from saber.ingest.verify import verify
from saber.raw_load import LoadError
from saber.size_report import format_report, measure
from saber.sources import (
    chadwick,
    fangraphs,
    lahman,
    mlb_schedule,
    retrosheet,
    savant,
    savant_fielding,
)
from saber.transform import run_transforms, unmatched_games

MAX_PROBLEMS_SHOWN = 20
LOADERS = {
    "lahman": lahman.load,
    "retrosheet": retrosheet.load,
    "chadwick": chadwick.load,
    "fangraphs": fangraphs.load,
    "mlb_schedule": mlb_schedule.load,  # game IDs only
    "savant": savant.load,
    "savant_fielding": savant_fielding.load,
}
# The two sites that might block scripts are last, so a block doesn't stop the other downloads.
FETCH_SOURCES = ("retrosheet", "chadwick", "fangraphs", "savant", "savant_fielding")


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
    if source == "savant_fielding":
        return savant_fielding.fetch(client, raw_dir, args.season, refresh=args.refresh)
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
        create_raw_tables(con)  # adds any raw column that is newer than the database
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
        return subprocess.run(command, check=False).returncode
    except KeyboardInterrupt:
        return 0


def cmd_mcp(_args: argparse.Namespace) -> int:
    """Serve the tools to a Claude app. Never print to standard output: it carries the protocol."""
    # Imported here: only this command needs the MCP SDK, which takes seconds to import.
    from saber import mcp_server

    db_path = get_settings().db_path
    if not db_path.exists():
        print(f"error: {db_path} does not exist. Run `saber load` first", file=sys.stderr)
        return 1
    mcp_server.serve(db_path)
    return 0


def _valid_range(args: argparse.Namespace) -> bool:
    """Fill in missing dates from the season, then check that the range is inside it."""
    window = SEASON_WINDOWS[args.season]
    args.start = args.start or window.start
    args.end = args.end or window.end
    if window.start <= args.start <= args.end <= window.end:
        return True
    print(
        f"error: need {window.start} <= start <= end <= {window.end}, "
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
    window = SEASON_WINDOWS[args.season]
    full_season = (args.start, args.end) == (window.start, window.end)
    r = verify(get_settings().raw_dir, args.start, args.end, window.games if full_season else None)
    for problem in r.problems[:MAX_PROBLEMS_SHOWN]:
        print(f"  {problem}")
    if len(r.problems) > MAX_PROBLEMS_SHOWN:
        print(f"  ... and {len(r.problems) - MAX_PROBLEMS_SHOWN} more")
    print(f"checked {r.days} days, {r.games} final games: {len(r.problems)} problems")
    return 1 if r.problems else 0


def cmd_rehearse(args: argparse.Namespace) -> int:
    """Replay a cached season as if it were in progress, in its own database."""
    s = get_settings()
    db_path = s.data_dir / "rehearsal" / f"{args.season}.duckdb"
    db_path.unlink(missing_ok=True)  # only ever a rehearsal's own file, rebuilt every time
    last = args.season - 1
    try:
        with connect(db_path) as con:
            counts = rehearsal.build(con, s.raw_dir, args.season, last)
            print(f"\n{rehearsal.report(con, counts)}")
            print(
                "\nStat, players, average and largest error with last season's constants, then ours"
            )
            for day in rehearsal.checkpoints(args.season):
                for row in rehearsal.constants_check(con, s.raw_dir, args.season, last, day):
                    stat, players, *errors = row
                    print(f"  {day}  {stat:<5} {players:>4}", *(f"{e:>8.4f}" for e in errors))
    except (LoadError, FileNotFoundError, duckdb.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_in_season(args: argparse.Namespace) -> int:
    """Build a season from in-season sources only, in its own database (M8, step a)."""
    s = get_settings()
    folder = s.data_dir / "in_season"
    db_path, truth_path = folder / f"{args.season}.duckdb", folder / f"{args.season}_truth.duckdb"
    try:
        db_path.unlink(missing_ok=True)  # only ever this command's own files, rebuilt every time
        with connect(db_path) as con:
            counts = in_season.build(con, s.raw_dir, args.season, args.register)
            for table in ("fct_games", "fct_batting_game", "fct_pitching_game", "dim_players"):
                print(f"built   analytics.{table}  {counts[f'analytics.{table}']:,} rows")
            players, share = in_season.unmatched(con)
            if players:
                print(
                    f"warning: {players} players have a temporary ID, with {share:.1%} of plate "
                    "appearances (staging.unmatched_ids)"
                )
            if args.check:
                truth_path.unlink(missing_ok=True)
                with connect(truth_path) as truth:
                    in_season.build_truth(truth, s.raw_dir, args.season)
                print(f"\n{in_season.report(in_season.prove(con, truth_path))}")
    except (LoadError, OSError, duckdb.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    """Run, resume or show a golden-set eval. Only --yes lets it send anything."""
    # Imported here: only this command needs the agent and the judge.
    from saber.agent.loop import agent_model
    from saber.evals import runner
    from saber.evals.golden import load_questions

    questions = load_questions()
    settings = get_settings()
    if not settings.db_path.exists():
        print(f"error: {settings.db_path} does not exist; run `saber load` first", file=sys.stderr)
        return 1
    if args.show or args.grade:
        path = args.show or args.grade
        run = runner.load_run(path)
        if args.grade:
            return _grade(path, run, questions)
        print(runner.summarize(run, questions))
        return 0
    if args.resume:
        path, run = args.resume, runner.load_run(args.resume)
        if run["context"] != runner.version_for(run.get("connector", False)):
            print(
                "error: what the model is told changed since this run; start a new one",
                file=sys.stderr,
            )
            return 1
    else:
        unknown = set(args.only or []) - {q.id for q in questions}
        if unknown:
            print(f"error: no question called {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        chosen = [
            q
            for q in questions
            if args.kind in (None, q.kind) and (not args.only or q.id in args.only)
        ]
        if not chosen or args.repeats < 1:
            kinds = ", ".join(sorted({q.kind for q in questions}))
            print(f"error: --kind is one of {kinds}; --repeats is 1 or more", file=sys.stderr)
            return 2
        path, run = runner.new_run(
            args.model or agent_model(), chosen, args.repeats, connector=args.connector
        )
    asks = runner.unanswered(run)
    where = "through the connector on your Claude plan" if run.get("connector") else "on the API"
    print(f"{run['model']}: {asks} answers to ask for, {where}")
    if os.environ.get("SABER_JUDGE") == "api":
        print("SABER_JUDGE=api: the judge will spend API money too")
    if asks and not args.yes:
        spend = "use your Claude plan" if run.get("connector") else "spend API money"
        print(f"Nothing was sent. Add --yes to {spend} on this run.")
        return 0
    stopped = runner.execute(path, run, questions)
    if not run["answers"]:
        print(f"error: {stopped or 'every question failed'}", file=sys.stderr)
        return 1
    print(runner.summarize(run, questions))
    print(f"Saved in {path}")
    if stopped or runner.unanswered(run):
        why = f"Stopped early. {stopped}" if stopped else "Some questions got no answer."
        print(f"{why}\nContinue with: saber eval --resume {path}")
        return 1
    return 0


def _grade(path: Path, run: dict[str, Any], questions: list[Any]) -> int:
    """Let the owner grade one answer per question, without showing the judge's grades."""
    from saber.evals import runner
    from saber.evals.golden import reference_rows

    by_id = {q.id: q for q in questions}
    todo = runner.ungraded_by_owner(run)
    for number, (key, question_id) in enumerate(todo, start=1):
        question = by_id[question_id]
        print(f"\n=== {number} of {len(todo)}: {' / '.join(question.turns)}")
        print(f"\n{run['answers'][key]['text']}\n\n--- Reference result")
        for row in reference_rows(get_settings().db_path, question_id):
            print("  " + ", ".join(f"{name}: {value}" for name, value in row.items()))
        print("--- Must have")
        print("\n".join(f"  - {check}" for check in question.must_have) or "  (right facts only)")
        reply = ""
        while reply not in {"y", "n", "q"}:
            reply = input("Correct? y, n, or q to stop: ").strip().lower()
        if reply == "q":
            break
        run["answers"][key]["owner"] = reply == "y"
        runner.save_run(path, run)
    same, graded, differ = runner.agreement(run)
    if runner.ungraded_by_owner(run):
        print("\nSaved. Run the same command to continue.")
        return 0
    print(f"\nYou and the eval agree on {same} of {graded}.")
    if differ:
        print("Different: " + ", ".join(differ))
    if graded and same / graded < runner.AGREEMENT_TARGET:
        print("Below the target (16 of 18): reword the judge's checks before trusting it.")
    return 0


def cmd_ratings(args: argparse.Namespace) -> int:
    """Print rated Ask answers as Markdown. Only reads: no chat changes and no file is written."""
    # Imported here: only this command needs the saved chats.
    from saber.app import chat, history

    # Windows gives piped output an older encoding that can't write every name or symbol.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ratings, unreadable = history.list_ratings()
    matching = [
        rating
        for rating in ratings
        if args.rating in (None, rating["rating"])
        and (args.since is None or rating["rated_at"].date() >= args.since)
    ]
    if matching:
        print(chat.ratings_report(matching, only=args.rating, limit=args.limit))
    elif ratings:
        print("No ratings match.")
    else:
        print("No rated answers yet. Rate an answer in the Ask tab first.")
    if unreadable:
        files = "1 chat file" if unreadable == 1 else f"{unreadable} chat files"
        print(f"\nSkipped {files} that couldn't be read.")
    return 0


def _day(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} isn't a date like 2026-12-29") from None


def _at_least_one(text: str) -> int:
    if not text.isdecimal() or int(text) < 1:
        raise argparse.ArgumentTypeError(f"{text!r} isn't a whole number of 1 or more")
    return int(text)


def _add_range(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--season", type=int, choices=SEASON_WINDOWS, default=SEASON, help=f"default: {SEASON}"
    )
    for flag, text in (
        ("--start", "first day (YYYY-MM-DD, default: season start)"),
        ("--end", "last day (YYYY-MM-DD, default: season end)"),
    ):
        parser.add_argument(flag, type=date.fromisoformat, help=text)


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
    sub.add_parser(
        "mcp", help="serve the agent's tools to a Claude app on this computer (docs/CONNECTOR.md)"
    ).set_defaults(func=cmd_mcp)
    evals = sub.add_parser("eval", help="ask the agent the golden questions and score it")
    evals.add_argument("--model", help="the agent's model (default: SABER_AGENT_MODEL or Sonnet)")
    evals.add_argument("--kind", help="only this kind of question, such as trap")
    evals.add_argument("--only", nargs="+", metavar="ID", help="only these questions, by id")
    evals.add_argument(
        "--connector",
        action="store_true",
        help="ask through the Claude connector, on your Claude plan instead of the API",
    )
    evals.add_argument("--repeats", type=int, default=3, help="times to ask each (default: 3)")
    evals.add_argument(
        "--yes", action="store_true", help="send the questions; without it, nothing is"
    )
    which = evals.add_mutually_exclusive_group()
    which.add_argument("--resume", type=Path, metavar="FILE", help="finish a stopped run")
    which.add_argument("--show", type=Path, metavar="FILE", help="print a saved run's scores")
    which.add_argument("--grade", type=Path, metavar="FILE", help="grade a run yourself")
    evals.set_defaults(func=cmd_eval)
    ratings = sub.add_parser("ratings", help="print rated Ask answers with their reasons and SQL")
    ratings.add_argument("--rating", choices=("down", "up"), help="only this rating")
    ratings.add_argument("--since", type=_day, metavar="DATE", help="rated from this date on")
    ratings.add_argument(
        "--limit", type=_at_least_one, default=20, help="most answers to print (default: 20)"
    )
    ratings.set_defaults(func=cmd_ratings)
    old_fetch = sub.add_parser("backfill", help="fetch MLB Stats API games (M7 rehearsal only)")
    _add_range(old_fetch)
    old_fetch.set_defaults(func=cmd_backfill)
    check = sub.add_parser("verify", help="check cached MLB Stats API games (M7 rehearsal only)")
    _add_range(check)
    check.set_defaults(func=cmd_verify)
    practice = sub.add_parser(
        "rehearse", help="replay a cached season day by day and compare it with Retrosheet (M7)"
    )
    practice.add_argument(
        "--season", type=int, choices=SEASON_WINDOWS, default=SEASON, help=f"default: {SEASON}"
    )
    practice.set_defaults(func=cmd_rehearse)
    current = sub.add_parser(
        "in-season", help="build a season without its Retrosheet or Lahman, in its own database"
    )
    current.add_argument("--season", type=int, choices=SEASON_WINDOWS, required=True)
    current.add_argument(
        "--register", metavar="DATE", help="use this older Chadwick Register, such as 2026-07-01"
    )
    current.add_argument(
        "--check", action="store_true", help="then compare every line with Retrosheet"
    )
    current.set_defaults(func=cmd_in_season)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
