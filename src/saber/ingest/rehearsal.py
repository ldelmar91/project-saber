"""Rehearse a season in progress: replay cached MLB Stats API days, then check against Retrosheet.

M7's test (design doc section 4). It supplies no stat to the warehouse and never opens it: the
replay has its own database. The season's own Lahman rows are never loaded, even when they exist,
because during a season there won't be any.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb

from saber.config import SEASON_WINDOWS, SQL_DIR
from saber.db import create_raw_tables
from saber.ingest.backfill import iter_days
from saber.load import load_day, team_codes
from saber.sources import chadwick, fangraphs, lahman, mlb_schedule, retrosheet
from saber.transform import run_transforms

KEYS = ("game_id", "team_id", "player_id")
CONTEXT = (*KEYS, "game_date", "completed_date")  # columns that aren't stats
PAIRS = {"batting": "analytics.fct_batting_game", "pitching": "analytics.fct_pitching_game"}


@dataclass(frozen=True)
class StatCheck:
    """How one stat compares over every line that both sources have."""

    table: str
    stat: str
    lines_differ: int
    api_total: int
    retrosheet_total: int


def build(
    con: duckdb.DuckDBPyConnection,
    raw_dir: Path,
    season: int,
    lahman_season: int,
    log: Callable[[str], None] = print,
) -> dict[str, int]:
    """Load the season as it would arrive, and return the rows in each table our pipeline built.

    `lahman_season` is the newest Lahman season that would exist during `season`.
    """
    if lahman_season >= season:
        raise ValueError(f"Lahman {lahman_season} would not exist during {season}")
    create_raw_tables(con)
    lahman.load(con, raw_dir, lahman_season)
    chadwick.load(con, raw_dir, season)
    retrosheet.load(con, raw_dir, season)
    mlb_schedule.load(con, raw_dir, season)
    replay(con, raw_dir, season, log)
    counts = run_transforms(con)
    build_provisional(con)
    return counts


def replay(
    con: duckdb.DuckDBPyConnection,
    raw_dir: Path,
    season: int,
    log: Callable[[str], None] = print,
) -> int:
    """Load each day of the season in order, a game on the day it finished. Returns the games."""
    window = SEASON_WINDOWS[season]
    codes = team_codes(season)
    games = 0
    for day in iter_days(window.start, window.end):
        games += load_day(con, raw_dir, day, codes).games
        if day.day == 1:
            log(f"{day}  {games:,} games so far")
    return games


def build_provisional(con: duckdb.DuckDBPyConnection) -> None:
    """Build the rehearsal schema: the API's lines under the warehouse's names and IDs."""
    con.execute("create schema if not exists rehearsal")
    for path in sorted((SQL_DIR / "rehearsal").glob("*.sql")):
        con.execute(path.read_text(encoding="utf-8"))


def compare_lines(con: duckdb.DuckDBPyConnection) -> list[StatCheck]:
    """Compare every shared stat, line by line, on the lines both sources have."""
    checks = []
    for table, truth in PAIRS.items():
        stats = [
            row[0]
            for row in con.execute(f"describe rehearsal.{table}").fetchall()
            if row[0] not in CONTEXT
        ]
        for stat in stats:
            row = con.execute(f"""
                select
                    count(*) filter (where a.{stat} is distinct from r.{stat}),
                    sum(a.{stat}), sum(r.{stat})
                from rehearsal.{table} as a
                inner join {truth} as r using ({", ".join(KEYS)})
            """).fetchone()
            checks.append(StatCheck(table, stat, *(int(value or 0) for value in row)))
    return checks


def missing_lines(con: duckdb.DuckDBPyConnection) -> dict[str, tuple[int, int, int]]:
    """Per table: lines in both, only in the API, and only in Retrosheet."""
    return {
        table: con.execute(f"""
            select
                count(*) filter (where a.game_id is not null and r.game_id is not null),
                count(*) filter (where r.game_id is null),
                count(*) filter (where a.game_id is null)
            from rehearsal.{table} as a
            full join {truth} as r using ({", ".join(KEYS)})
        """).fetchone()
        for table, truth in PAIRS.items()
    }


def standings_gaps(con: duckdb.DuckDBPyConnection) -> list[tuple]:
    """Return (day, team, API W, API L, Retrosheet W, Retrosheet L) wherever records differ.

    The API's record on a day holds the games finished by then. Retrosheet's counts a suspended
    game on the day it started, so the two can differ until that game is completed.
    """
    return con.execute("""
        with api as (
            select completed_date as day, team_id, sum(win) as w, sum(1 - win) as l
            from (
                select completed_date, home_team_id as team_id,
                    (home_score > away_score)::integer as win
                from rehearsal.games
                union all
                select completed_date, away_team_id, (away_score > home_score)::integer
                from rehearsal.games
            )
            group by all
        ),
        retro as (
            select game_date as day, team_id, sum(wins) as w, sum(losses) as l
            from analytics.fct_team_game
            group by all
        ),
        days as (select distinct day from (select day from api union all select day from retro)),
        teams as (select distinct team_id from retro),
        records as (
            select
                d.day, t.team_id,
                sum(coalesce(a.w, 0)) over run as api_w, sum(coalesce(a.l, 0)) over run as api_l,
                sum(coalesce(r.w, 0)) over run as w, sum(coalesce(r.l, 0)) over run as l
            from days as d
            cross join teams as t
            left join api as a on a.day = d.day and a.team_id = t.team_id
            left join retro as r on r.day = d.day and r.team_id = t.team_id
            window run as (partition by t.team_id order by d.day)
        )
        select day, team_id, api_w::int, api_l::int, w::int, l::int
        from records
        where api_w <> w or api_l <> l
        order by day, team_id
    """).fetchall()


def unknown_players(con: duckdb.DuckDBPyConnection) -> int:
    """Count the players with a line who have no Retrosheet ID in the Chadwick Register."""
    return con.execute("""
        select count(distinct player_id)
        from (
            select player_id from rehearsal.batting
            union all
            select player_id from rehearsal.pitching
        )
        where player_id like 'mlb:%'
    """).fetchone()[0]


def checkpoints(season: int) -> list[date]:
    """Four days to look at the constants: the ends of April and May, mid-July and the last day."""
    return [
        date(season, 4, 30),
        date(season, 5, 31),
        date(season, 7, 15),
        SEASON_WINDOWS[season].end,
    ]


def constants_check(
    con: duckdb.DuckDBPyConnection, raw_dir: Path, season: int, last: int, day: date
) -> list[tuple]:
    """Compare three ways to fill in the yearly constants on one day of the season.

    Returns (stat, players, then the average and largest error with last season's constants, then
    the same with our own league averages to date). An error is the distance from the number the
    warehouse will give for the same dates once the season's final constants are out. wOBA's
    weights stay last season's in both, because working out new ones needs play-by-play. wRC+
    leaves out the park, which is the same in all three. Batters need 100 PA, pitchers 20 innings.
    """
    paths = [str(fangraphs.season_file(raw_dir, year, "constants")) for year in (last, season)]
    return con.execute(
        """
        with constants as (select * from read_csv($paths, union_by_name = true)),
        old as (select * from constants where "Season" = $last),
        new as (select * from constants where "Season" = $season),
        bat as (
            select
                player_id, sum(plate_appearances) as pa,
                sum(walks - intentional_walks) as bb, sum(hit_by_pitch) as hbp,
                sum(hits - doubles - triples - home_runs) as b1, sum(doubles) as b2,
                sum(triples) as b3, sum(home_runs) as hr, sum(runs) as r,
                sum(at_bats + walks - intentional_walks + sacrifice_flies + hit_by_pitch) as denom
            from rehearsal.batting where completed_date <= $day group by player_id
        ),
        woba as (
            select
                b.pa, b.denom,
                (o."wBB" * bb + o."wHBP" * hbp + o."w1B" * b1 + o."w2B" * b2 + o."w3B" * b3
                    + o."wHR" * hr) / nullif(denom, 0) as w_old,
                (n."wBB" * bb + n."wHBP" * hbp + n."w1B" * b1 + n."w2B" * b2 + n."w3B" * b3
                    + n."wHR" * hr) / nullif(denom, 0) as w_new
            from bat as b cross join old as o cross join new as n
        ),
        league as (
            select
                (select sum(w_old * denom) / sum(denom) from woba) as woba,
                (select sum(r) / sum(pa) from bat) as rpa
        ),
        plus as (
            select
                pa, w_old, w_new,
                100 * ((w_old - o."wOBA") / o."wOBAScale" + o."R/PA") / o."R/PA" as p_old,
                100 * ((w_old - l.woba) / o."wOBAScale" + l.rpa) / l.rpa as p_own,
                100 * ((w_new - n."wOBA") / n."wOBAScale" + n."R/PA") / n."R/PA" as p_new
            from woba cross join old as o cross join new as n cross join league as l
        ),
        pit as (
            select
                player_id, sum(outs_pitched) as outs, sum(earned_runs) as er,
                13 * sum(home_runs_allowed) + 3 * sum(walks_allowed + hit_batters)
                    - 2 * sum(pitcher_strikeouts) as points
            from rehearsal.pitching where completed_date <= $day group by player_id
        ),
        fip as (
            select
                p.outs, o."cFIP" - n."cFIP" as e_old,
                (select 27 * sum(er) / sum(outs) - 3 * sum(points) / sum(outs) from pit)
                    - n."cFIP" as e_own
            from pit as p cross join old as o cross join new as n
        )
        select 'wOBA', count(*), avg(abs(w_old - w_new)), max(abs(w_old - w_new)),
            avg(abs(w_old - w_new)), max(abs(w_old - w_new))
        from plus where pa >= 100
        union all
        select 'wRC+', count(*), avg(abs(p_old - p_new)), max(abs(p_old - p_new)),
            avg(abs(p_own - p_new)), max(abs(p_own - p_new))
        from plus where pa >= 100
        union all
        select 'FIP', count(*), avg(abs(e_old)), max(abs(e_old)), avg(abs(e_own)), max(abs(e_own))
        from fip where outs >= 60
        """,
        {"paths": paths, "last": last, "season": season, "day": day},
    ).fetchall()


def report(con: duckdb.DuckDBPyConnection, counts: dict[str, int]) -> str:
    """Summarize the rehearsal as text. Totals and counts only, never a player's line."""
    lines = ["Tables our pipeline leaves empty without this season's Lahman, Savant or FanGraphs:"]
    lines += [f"  {table}" for table, rows in counts.items() if rows == 0]
    lines.append("\nGame lines: in both, only in the API, only in Retrosheet")
    lines += [f"  {t:<9} {b:>7,} {a:>5,} {r:>5,}" for t, (b, a, r) in missing_lines(con).items()]
    lines.append("\nStats that differ: lines, API total, Retrosheet total")
    checks = compare_lines(con)
    lines += [
        f"  {c.table:<9} {c.stat:<28} {c.lines_differ:>6,} {c.api_total:>8,} "
        f"{c.retrosheet_total:>8,}"
        for c in checks
        if c.lines_differ
    ]
    same = sum(not c.lines_differ for c in checks)
    lines.append(f"  the other {same} of {len(checks)} stats are the same in every line")
    gaps = standings_gaps(con)
    lines.append(f"\nTeam records that differ on some day: {len(gaps)} team-days")
    lines += [
        f"  {d}  {t}  API {aw}-{al}  Retrosheet {w}-{lo}" for d, t, aw, al, w, lo in gaps[:40]
    ]
    lines.append(f"\nPlayers without a Retrosheet ID: {unknown_players(con)}")
    return "\n".join(lines)
