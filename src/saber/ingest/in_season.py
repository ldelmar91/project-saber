"""Build a season from in-season sources only, in its own database, then check it.

M8 step (a), from docs/INGEST_DESIGN.md. The database never sees the season's Retrosheet, Lahman
or final FanGraphs files, so it holds what would exist while the season is played. `check` then
compares it with a copy that has made the switch to Retrosheet.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import duckdb

from saber import metrics
from saber.config import SEASON_WINDOWS, SQL_DIR
from saber.db import connect, create_raw_tables, transaction
from saber.ingest.backfill import iter_days
from saber.load import load_day, team_codes
from saber.sources import chadwick, fangraphs, lahman, mlb_schedule, retrosheet, savant
from saber.transform import run_transforms

# The models that depend on FanGraphs' constants, in build order.
CONSTANT_MODELS = (
    "staging/20_fangraphs_constants", "staging/21_fangraphs_park_factors",
    "analytics/20_season_constants", "analytics/21_park_factors", "analytics/22_league_baselines",
)  # fmt: skip
# Metric columns that can't match: labels, names the switched copy lacks, and stats that need
# plays or fielding totals the box scores don't give.
NOT_COMPARED = {
    "source", "counts_source", "player_name", "wpa", "pitcher_wpa", "war", "batter_war",
    "pitcher_war", "double_plays",
}  # fmt: skip
# Stats that use the constants, with the count and minimum for a fair average error.
CONSTANT_STATS = (
    ("woba", "plate_appearances", 100), ("wrc_plus", "plate_appearances", 100),
    ("fip", "outs_pitched", 60),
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
    # Only counted: matching Savant's games after the switch needs that season's Lahman.
    pitches: int = 0
    unmatched_pitches: int = 0  # no game, team, batter or pitcher
    games_without_pitches: int = 0
    # With the season's final constants. Per metric: rows compared, rows on one side only, and
    # the rows that differ in each column.
    metrics: dict[str, tuple[int, int, dict[str, int]]] = field(default_factory=dict)
    # With last season's constants. Stat, players, average error, largest error.
    errors: list[tuple[str, int, float, float]] = field(default_factory=list)


def build(
    con: duckdb.DuckDBPyConnection,
    raw_dir: Path,
    season: int,
    edition: str | None = None,
    log: Callable[[str], None] = print,
) -> dict[str, int]:
    """Load the season day by day as it would arrive, and return the rows in each model.

    `edition` is the Chadwick Register copy to use, such as 2026-07-01. Lahman and FanGraphs'
    constants are last season's.
    """
    create_raw_tables(con)
    lahman.load(con, raw_dir, season - 1)
    chadwick.load(con, raw_dir, season, edition)
    if _has_constants(raw_dir, season - 1):
        fangraphs.load_constants(con, raw_dir, season - 1)
    else:
        log(f"warning: no FanGraphs constants for {season - 1}, so wOBA, wRC+ and FIP are blank")
    with transaction(con):
        mlb_schedule.load_teams(con)
    codes = team_codes(season)
    window = SEASON_WINDOWS[season]
    games = 0
    for day in iter_days(window.start, window.end):
        games += load_day(con, raw_dir, day, codes).games
        if day.day == 1:
            log(f"{day}  {games:,} games so far")
    finished = dict(con.execute("select game_pk, official_date from raw.schedule_games").fetchall())
    if without := savant.load_games(con, raw_dir, season, finished):
        log(f"warning: {len(without):,} games have no Savant pitches, so Statcast stats lack them")
    return run_transforms(con)


def _has_constants(raw_dir: Path, season: int) -> bool:
    return all(fangraphs.season_file(raw_dir, season, table).exists() for table in fangraphs.GUTS)


def check(db_path: Path, raw_dir: Path, season: int) -> Proof:
    """Compare a database `build` made with Retrosheet, and return what differs.

    Makes two copies beside it: one switched to Retrosheet with today's register and the season's
    final constants, and one that only gets those constants. `db_path` itself isn't changed, and
    must not be open.
    """
    truth_path = db_path.with_name(f"{db_path.stem}_truth.duckdb")
    final_path = db_path.with_name(f"{db_path.stem}_final.duckdb")
    for path in (truth_path, final_path):
        shutil.copyfile(db_path, path)
    with connect(truth_path) as truth:
        retrosheet.load(truth, raw_dir, season)
        chadwick.load(truth, raw_dir, season)
        fangraphs.load_constants(truth, raw_dir, season)
        run_transforms(truth)
        wanted = _metric_rows(truth, season)
    with connect(final_path) as final:
        fangraphs.load_constants(final, raw_dir, season)
        for model in CONSTANT_MODELS:
            final.execute((SQL_DIR / f"{model}.sql").read_text(encoding="utf-8"))
        with_final = _metric_rows(final, season)
    with connect(db_path, read_only=True) as con:
        with_last = _metric_rows(con, season)
        proof = prove(con, truth_path)
        real = dict(con.execute("select player_id, retrosheet_id from real_ids").fetchall())
    for name, rows in wanted.items():
        proof.metrics[name] = _compare_rows(with_final[name], rows, real)
    proof.errors = _errors(
        with_last["advanced_season_lines"], wanted["advanced_season_lines"], real
    )
    return proof


def _metric_rows(con: duckdb.DuckDBPyConnection, season: int) -> dict[str, metrics.Rows]:
    """Return the season's lines and standings, by metric."""
    return {
        "standings": metrics.standings(con, *metrics.season_dates(con, season)),
        "team_season_lines": metrics.team_season_lines(con, season, season),
        "batting_season_lines": metrics.batting_season_lines(con, season, season),
        "pitching_season_lines": metrics.pitching_season_lines(con, season, season),
        "advanced_season_lines": metrics.advanced_season_lines(con, season, season),
    }


def _by_key(rows: metrics.Rows, real: dict[str, str]) -> dict[str, dict]:
    """Key rows on the player's real ID, or on the team when they have no player."""
    if rows and "player_id" not in rows[0]:
        return {row["team_id"]: row for row in rows}
    ids = {row["player_id"]: real.get(row["player_id"], row["player_id"]) for row in rows}
    return {ids[row["player_id"]]: row | {"player_id": ids[row["player_id"]]} for row in rows}


def _compare_rows(
    ours: metrics.Rows, theirs: metrics.Rows, real: dict[str, str]
) -> tuple[int, int, dict[str, int]]:
    """Return the rows on both sides, the rows on one side, and the differences per column."""
    mine, wanted = _by_key(ours, real), _by_key(theirs, real)
    both = mine.keys() & wanted.keys()
    differ: dict[str, int] = {}
    for key in both:
        for column, value in wanted[key].items():
            if column not in NOT_COMPARED and mine[key][column] != value:
                differ[column] = differ.get(column, 0) + 1
    return len(both), len(mine.keys() ^ wanted.keys()), differ


def _errors(
    ours: metrics.Rows, theirs: metrics.Rows, real: dict[str, str]
) -> list[tuple[str, int, float, float]]:
    """Return how far last season's constants put each stat from its final value."""
    mine, wanted = _by_key(ours, real), _by_key(theirs, real)
    errors = []
    for stat, count, minimum in CONSTANT_STATS:
        gaps = [
            abs(row[stat] - wanted[key][stat])
            for key, row in mine.items()
            if key in wanted
            and (row[count] or 0) >= minimum
            and row[stat] is not None
            and wanted[key][stat] is not None
        ]
        if gaps:
            errors.append((stat, len(gaps), sum(gaps) / len(gaps), max(gaps)))
    return errors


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
    proof.pitches, proof.unmatched_pitches = con.execute("""
        select count(*), count(*) filter (
            where batting_team_id is null or batter_id is null or pitcher_id is null)
        from analytics.fct_pitches
    """).fetchone()
    proof.games_without_pitches = con.execute("""
        select count(*) from analytics.fct_games
        where game_id not in (select game_id from analytics.fct_pitches where game_id is not null)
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
    lines.append(
        f"Savant pitches: {proof.pitches:,}, with no game, team or player: "
        f"{proof.unmatched_pitches:,}. Games without pitches: {proof.games_without_pitches:,}"
    )
    if proof.metrics:
        lines.append(
            "\nMetrics with the final constants: rows, rows on one side, columns that differ"
        )
    for name, (rows, one_side, differ) in proof.metrics.items():
        named = ", ".join(f"{column} ({count})" for column, count in sorted(differ.items()))
        lines.append(f"  {name:<22} {rows:>6,} {one_side:>4,}  {named or 'none'}")
    if proof.errors:
        lines.append("\nWith last season's constants: players, average error, largest error")
    lines += [f"  {s:<9} {n:>5,} {mean:>8.4f} {most:>8.4f}" for s, n, mean, most in proof.errors]
    return "\n".join(lines)
