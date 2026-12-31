"""Build a season from in-season sources only, in its own database, then check it.

M8 step (a), from docs/INGEST_DESIGN.md. The database never sees the season's Retrosheet or
Lahman files, so it holds what would exist while the season is played. `prove` then compares it
with Retrosheet, which stays in a second database.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import duckdb

from saber.config import SEASON_WINDOWS, SQL_DIR
from saber.db import create_raw_tables, transaction
from saber.ingest.backfill import iter_days
from saber.load import load_day, team_codes
from saber.sources import chadwick, lahman, mlb_schedule, retrosheet
from saber.transform import run_transforms

# The staging models the truth database needs. The rest would only slow it down.
TRUTH_MODELS = (
    "06_retrosheet_games", "07_retrosheet_team_games", "08_retrosheet_batting",
    "09_retrosheet_pitching", "10_chadwick_people",
)  # fmt: skip
# Table to compare, its key, and columns the API has no value for or defines differently.
LINES = {
    "fct_team_game": (
        "retrosheet_team_games",
        ("game_id", "team_id"),
        ("manager_id", "left_on_base", "reached_with_no_out_made", "team_earned_runs",
         "putouts", "assists", "double_plays", "triple_plays", "passed_balls"),
    ),
    "fct_batting_game": (
        "retrosheet_batting",
        ("game_id", "team_id", "player_id"),
        ("played_designated_hitter", "pinch_hit", "pinch_ran", "reached_with_no_out_made"),
    ),
    "fct_pitching_game": (
        "retrosheet_pitching",
        ("game_id", "team_id", "player_id"),
        ("pitching_order",),
    ),
    "fct_games": (
        "retrosheet_games",
        ("game_id",),
        ("ballpark_id", "start_time", "duration_minutes", "attendance", "used_designated_hitter",
         "temperature_f", "has_play_by_play"),
    ),
}  # fmt: skip


@dataclass(frozen=True)
class Difference:
    """One column whose values differ on lines both sources have."""

    table: str
    column: str
    lines: int
    ours: (
        float | None
    )  # the column's total on every shared line, or None if there is nothing to add up
    retrosheet: float | None


@dataclass
class Proof:
    """How the in-season database compares with Retrosheet."""

    # Per table: lines in both, only ours, only Retrosheet's.
    lines: dict[str, tuple[int, int, int]] = field(default_factory=dict)
    differences: list[Difference] = field(default_factory=list)
    columns: int = 0
    temporary_ids: int = 0
    unresolved_ids: int = 0  # temporary IDs that today's register still can't replace
    unnamed: int = 0  # players or teams with a line and no name


def build(
    con: duckdb.DuckDBPyConnection,
    raw_dir: Path,
    season: int,
    edition: str | None = None,
    log: Callable[[str], None] = print,
) -> dict[str, int]:
    """Load the season day by day as it would arrive, and return the rows in each model.

    `edition` is the Chadwick Register copy to use, such as 2026-07-01. Lahman is last season's.
    """
    create_raw_tables(con)
    lahman.load(con, raw_dir, season - 1)
    chadwick.load(con, raw_dir, season, edition)
    with transaction(con):
        mlb_schedule.load_teams(con)
    codes = team_codes(season)
    window = SEASON_WINDOWS[season]
    games = 0
    for day in iter_days(window.start, window.end):
        games += load_day(con, raw_dir, day, codes).games
        if day.day == 1:
            log(f"{day}  {games:,} games so far")
    return run_transforms(con)


def build_truth(con: duckdb.DuckDBPyConnection, raw_dir: Path, season: int) -> None:
    """Load Retrosheet's season and today's register, with only the staging `prove` needs."""
    create_raw_tables(con)
    retrosheet.load(con, raw_dir, season)
    chadwick.load(con, raw_dir, season)
    con.execute("create schema if not exists staging")
    for model in TRUTH_MODELS:
        con.execute((SQL_DIR / "staging" / f"{model}.sql").read_text(encoding="utf-8"))


def prove(con: duckdb.DuckDBPyConnection, truth_path: Path) -> Proof:
    """Compare every line and shared column with Retrosheet's. Changes neither database.

    Games pair up on the ID we expected Retrosheet to use. Temporary player IDs are looked up in
    the truth database's newer register, as the switch after the season will do.
    """
    con.execute(f"attach '{truth_path.as_posix()}' as truth (read_only)")
    try:
        return _prove(con)
    finally:
        con.execute("detach truth")


def _prove(con: duckdb.DuckDBPyConnection) -> Proof:
    con.execute("""
        create or replace temp table real_ids as
        select l.player_id, l.is_temporary,
            if(l.is_temporary, c.retrosheet_id, l.player_id) as retrosheet_id
        from staging.mlb_player_links as l
        left join truth.staging.chadwick_people as c on c.mlb_id = l.mlb_id
    """)
    proof = Proof()
    proof.temporary_ids, proof.unresolved_ids = con.execute("""
        select count(*) filter (where is_temporary), count(*) filter (where retrosheet_id is null)
        from real_ids
    """).fetchone()
    proof.unnamed = con.execute("""
        select count(distinct b.player_id) filter (where p.player_name is null)
            + count(distinct b.team_id) filter (where t.team_name is null)
        from analytics.fct_batting_game as b
        left join analytics.dim_players as p on p.player_id = b.player_id
        left join analytics.dim_teams as t on t.season = b.season and t.team_id = b.team_id
    """).fetchone()[0]
    for table, (source, keys, skipped) in LINES.items():
        _compare(con, proof, table, source, keys, skipped)
    return proof


def _compare(
    con: duckdb.DuckDBPyConnection,
    proof: Proof,
    table: str,
    source: str,
    keys: tuple[str, ...],
    skipped: tuple[str, ...],
) -> None:
    """Add one table's line counts and differing columns to the proof."""
    truth = f"truth.staging.{source}"
    kinds = {row[0]: row[1] for row in con.execute(f"describe analytics.{table}").fetchall()}
    player_columns = [c for c in kinds if c == "player_id" or c.endswith("_pitcher_id")]
    # Swap in the IDs Retrosheet uses, so the two sides can be joined.
    swaps = ["g.expected_retrosheet_id as game_id"]
    swaps += [f"p{i}.retrosheet_id as {c}" for i, c in enumerate(player_columns)]
    joins = "".join(
        f" left join real_ids as p{i} on p{i}.player_id = a.{c}"
        for i, c in enumerate(player_columns)
    )
    con.execute(f"""
        create or replace temp table ours as
        select a.* replace ({", ".join(swaps)})
        from analytics.{table} as a
        inner join staging.mlb_games as g on g.game_id = a.game_id{joins}
    """)
    using = ", ".join(keys)
    proof.lines[table] = con.execute(f"""
        select
            count(*) filter (where o.season is not null and r.season is not null),
            count(*) filter (where r.season is null),
            count(*) filter (where o.season is null)
        from ours as o full join {truth} as r using ({using})
    """).fetchone()
    columns = [c for c in kinds if c not in keys and c not in skipped]
    proof.columns += len(columns)
    numeric = {c for c in columns if kinds[c] in ("INTEGER", "BIGINT", "HUGEINT")}
    parts = []
    for c in columns:
        totals = f"sum(o.{c}), sum(r.{c})" if c in numeric else "null, null"
        parts.append(f"count(*) filter (where o.{c} is distinct from r.{c}), {totals}")
    row = con.execute(
        f"select {', '.join(parts)} from ours as o inner join {truth} as r using ({using})"
    ).fetchone()
    for i, c in enumerate(columns):
        lines, ours, theirs = row[3 * i : 3 * i + 3]
        if lines:
            proof.differences.append(Difference(table, c, lines, ours, theirs))


def unmatched(con: duckdb.DuckDBPyConnection) -> tuple[int, float]:
    """Return the players on a temporary ID, and their share of all plate appearances."""
    return con.execute("""
        select count(*), coalesce(
            sum(plate_appearances)
                / (select nullif(sum(plate_appearances), 0) from staging.mlb_batting), 0)
        from staging.unmatched_ids
    """).fetchone()


def report(proof: Proof) -> str:
    """Summarize the proof as text. Counts and totals only, never a player's line."""
    lines = ["Lines: in both, only ours, only Retrosheet's"]
    lines += [f"  {t:<18} {b:>7,} {a:>5,} {r:>5,}" for t, (b, a, r) in proof.lines.items()]
    lines.append("\nColumns that differ: lines, our total, Retrosheet's total")
    lines += [
        f"  {d.table:<18} {d.column:<28} {d.lines:>6,}"
        + "".join(f" {t:>9,}" if t is not None else "         -" for t in (d.ours, d.retrosheet))
        for d in proof.differences
    ]
    lines.append(
        f"  the other {proof.columns - len(proof.differences)} of {proof.columns} are the same"
    )
    lines.append(
        f"\nTemporary IDs: {proof.temporary_ids}, of which today's register can't replace "
        f"{proof.unresolved_ids}"
    )
    lines.append(f"Players and teams without a name: {proof.unnamed}")
    return "\n".join(lines)
