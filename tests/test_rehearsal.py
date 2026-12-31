"""Tests for the season rehearsal's rules, with hand-made rows."""

import pytest

from saber.db import connect, create_raw_tables
from saber.ingest.rehearsal import (
    PAIRS,
    build,
    build_provisional,
    compare_lines,
    missing_lines,
    standings_gaps,
    unknown_players,
)
from saber.load import BATTING_STATS, PITCHING_STATS, _pick

SEA, OAK = 136, 133


@pytest.fixture
def con():
    with connect(":memory:") as connection:
        create_raw_tables(connection)
        connection.execute("""
            create schema staging;
            create schema analytics;
            insert into raw.mlb_teams (franchise_id, mlb_team_id)
                select * from (values ('SEA', 136), ('OAK', 133)) as t (franchise_id, mlb_team_id);
            create table staging.lahman_teams as
                select * from (values (2024, 'SEA', 'SEA'), (2024, 'OAK', 'OAK'))
                    as t (season, franchise_id, team_id);
            create table staging.chadwick_people as select 1 as mlb_id, 'known001' as retrosheet_id;
        """)
        yield connection


def add_game(con, pk, start, done=None, number=1, header="N", home=SEA, away=OAK, score=(1, 0)):
    con.execute(
        """
        insert into raw.schedule_games (completed_date, official_date, game_pk, game_date,
            game_type, double_header, game_number, detailed_state, away_team_id, home_team_id,
            home_score, away_score)
        values (?, ?, ?, ?, 'R', ?, ?, 'Final', ?, ?, ?, ?)
        """,
        [done or start, start, pk, start, header, number, away, home, *score],
    )


def add_line(con, table, stats, pk, player, **values):
    row = _pick(dict.fromkeys(stats, 0), stats) | values
    row |= {"completed_date": "2025-04-01", "official_date": "2025-04-01", "game_pk": pk}
    row |= {"team_id": SEA, "player_id": player, "full_name": "Someone"}
    con.execute(
        f"insert into raw.{table} ({', '.join(row)}) values ({', '.join('?' * len(row))})",
        list(row.values()),
    )


def game_ids(con):
    build_provisional(con)
    return dict(con.execute("select game_pk, game_id from rehearsal.games").fetchall())


def test_game_ids_follow_retrosheets_numbering(con):
    add_game(con, 1, "2025-04-01")
    add_game(con, 2, "2025-04-02", number=1, header="S")
    add_game(con, 3, "2025-04-02", number=2, header="S")
    # Marked as a doubleheader, but the second game was postponed.
    add_game(con, 4, "2025-04-03", number=1, header="S")
    assert game_ids(con) == {
        1: "SEA202504010",
        2: "SEA202504021",
        3: "SEA202504022",
        4: "SEA202504030",
    }


def test_a_team_code_that_changed_after_the_last_lahman_season(con):
    """Regression: the Athletics' whole 2025 season went missing under 2024's code."""
    add_game(con, 1, "2025-04-01", home=OAK, away=SEA)
    assert game_ids(con) == {1: "ATH202504010"}


def test_a_player_without_a_retrosheet_id_is_kept(con):
    add_game(con, 1, "2025-04-01")
    add_line(con, "boxscore_batting", BATTING_STATS, 1, 1, hits=2)
    add_line(con, "boxscore_batting", BATTING_STATS, 1, 999, hits=1)
    build_provisional(con)
    rows = con.execute("select player_id, team_id, hits from rehearsal.batting order by 1")
    assert rows.fetchall() == [("known001", "SEA", 2), ("mlb:999", "SEA", 1)]
    assert unknown_players(con) == 1


def test_compare_finds_a_changed_stat_and_a_missing_line(con):
    add_game(con, 1, "2025-04-01")
    add_line(con, "boxscore_batting", BATTING_STATS, 1, 1, hits=2)
    add_line(con, "boxscore_pitching", PITCHING_STATS, 1, 1, outs=3)
    build_provisional(con)
    con.execute(f"create table {PAIRS['batting']} as select * from rehearsal.batting")
    con.execute(f"create table {PAIRS['pitching']} as select * from rehearsal.pitching limit 0")
    con.execute(f"update {PAIRS['batting']} set hits = 1")  # a hit that was changed to an error
    changed = [c for c in compare_lines(con) if c.lines_differ]
    assert [(c.table, c.stat, c.api_total, c.retrosheet_total) for c in changed] == [
        ("batting", "hits", 2, 1)
    ]
    assert missing_lines(con) == {"batting": (1, 0, 0), "pitching": (0, 1, 0)}


def test_a_suspended_game_counts_only_once_it_is_finished(con):
    add_game(con, 1, "2025-04-01", done="2025-04-03")
    add_game(con, 2, "2025-04-02")
    build_provisional(con)
    con.execute("""
        create table analytics.fct_team_game as
        select * from (values
            (date '2025-04-01', 'SEA', 1, 0), (date '2025-04-01', 'ATH', 0, 1),
            (date '2025-04-02', 'SEA', 1, 0), (date '2025-04-02', 'ATH', 0, 1)
        ) as t (game_date, team_id, wins, losses)
    """)
    gaps = [(str(day), team, w, rw) for day, team, w, _, rw, _ in standings_gaps(con)]
    # Behind by one until April 3, then level.
    assert gaps == [
        ("2025-04-01", "ATH", 0, 0),
        ("2025-04-01", "SEA", 0, 1),
        ("2025-04-02", "ATH", 0, 0),
        ("2025-04-02", "SEA", 1, 2),
    ]


def test_the_seasons_own_lahman_is_refused(con, tmp_path):
    with pytest.raises(ValueError, match="would not exist"):
        build(con, tmp_path, 2025, 2025)
