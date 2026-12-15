"""Tests for loading cached MLB Stats API games into DuckDB, using tiny hand-made files."""

import json
from datetime import date

import duckdb
import pytest

from saber.db import connect, create_raw_tables
from saber.load import BATTING_STATS, PITCHING_STATS, load_day

TABLES = ("schedule_games", "boxscore_team", "boxscore_batting", "boxscore_pitching")
START, RESUMED = date(2025, 5, 19), date(2025, 5, 21)
DAY = date(2025, 5, 1)


@pytest.fixture
def con():
    with connect(":memory:") as connection:
        create_raw_tables(connection, "raw_mlb")
        yield connection


def game(pk, official=DAY, coded="F", **extra):
    return {
        "gamePk": pk,
        "officialDate": official.isoformat(),
        "gameDate": f"{official}T23:40:00Z",
        "gameType": "R",
        "doubleHeader": "N",
        "gameNumber": 1,
        "dayNight": "night",
        "scheduledInnings": 9,
        "status": {"codedGameState": coded, "detailedState": "Final"},
        "venue": {"id": 5, "name": "Test Park"},
        "teams": {
            "away": {"team": {"id": 1}, "score": 3},
            "home": {"team": {"id": 2}, "score": 2},
        },
    } | extra


def player(player_id, batting=None, pitching=None, **extra):
    return {
        "person": {"id": player_id, "fullName": f"Player {player_id}"},
        "position": {"abbreviation": "SS"},
        "stats": {"batting": batting or {}, "pitching": pitching or {}},
        "seasonStats": {"batting": {"homeRuns": 99}},
    } | extra


def side(team_id, home_runs):
    batting = dict.fromkeys(BATTING_STATS, 0) | {"homeRuns": home_runs}
    pitching = dict.fromkeys(PITCHING_STATS, 0) | {"outs": 19}
    first = team_id * 10
    return {
        "team": {
            "id": team_id,
            "name": f"Team {team_id}",
            "abbreviation": f"T{team_id}",
            "league": {"id": 103, "name": "American League"},
            "division": {"id": 200, "name": "American League West"},
        },
        "teamStats": {
            "batting": {"runs": 3, "hits": 7, "leftOnBase": 4},
            "fielding": {"errors": 1},
        },
        "players": {
            "a": player(first, batting=batting, battingOrder="301"),
            "b": player(first + 1, pitching=pitching),
            "c": player(first + 2),  # on the bench
        },
    }


def write_day(raw_dir, day, *games, home_runs=1):
    """Cache a schedule for `day` and a boxscore for each game."""
    listing = {"dates": [{"date": day.isoformat(), "games": list(games)}] if games else []}
    write(raw_dir / "schedule" / f"{day}.json", listing)
    for g in games:
        teams = {"away": side(1, home_runs), "home": side(2, 0)}
        write(raw_dir / "boxscore" / f"{g['gamePk']}.json", {"teams": teams})


def write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body))


def snapshot(con):
    """Every row of every raw table, without the load timestamp."""
    return {
        t: con.execute(f"select * exclude (_loaded_at) from raw.{t} order by all").fetchall()
        for t in TABLES
    }


def loaded_games(con):
    return con.execute(
        "select game_pk, completed_date, official_date from raw.schedule_games order by game_pk"
    ).fetchall()


def test_values_land_in_the_right_columns(con, tmp_path):
    write_day(tmp_path, DAY, game(1))
    result = load_day(con, tmp_path, DAY)
    assert (result.games, result.batting_rows, result.pitching_rows) == (1, 2, 2)
    assert con.execute(
        "select away_team_id, home_team_id, away_score, home_score from raw.schedule_games"
    ).fetchall() == [(1, 2, 3, 2)]
    assert con.execute(
        "select team_id, side, runs, hits, errors from raw.boxscore_team order by team_id"
    ).fetchall() == [(1, "away", 3, 7, 1), (2, "home", 3, 7, 1)]
    # Per-game home runs, not the 99 in seasonStats. The bench player has no row.
    assert con.execute(
        "select player_id, team_id, batting_order, home_runs from raw.boxscore_batting order by 1"
    ).fetchall() == [(10, 1, 301, 1), (20, 2, 301, 0)]
    assert con.execute(
        "select player_id, team_id, outs from raw.boxscore_pitching order by 1"
    ).fetchall() == [(11, 1, 19), (21, 2, 19)]


def test_suspended_game_loads_only_on_the_day_it_finished(con, tmp_path):
    # The API lists it as final on both days, with the start date as officialDate on both.
    write_day(tmp_path, START, game(1, START, resumeGameDate="2025-05-21"), game(2, START))
    write_day(tmp_path, RESUMED, game(1, START, resumedFromDate="2025-05-19"), game(3, RESUMED))

    load_day(con, tmp_path, START)
    assert loaded_games(con) == [(2, START, START)]
    for table in TABLES:  # nor any player or team stats
        query = f"select count(*) from raw.{table} where game_pk = 1"
        assert con.execute(query).fetchone() == (0,)

    load_day(con, tmp_path, RESUMED)
    expected = [(1, RESUMED, START), (2, START, START), (3, RESUMED, RESUMED)]
    assert loaded_games(con) == expected

    # Reloading the start date must not touch the suspended game's rows.
    load_day(con, tmp_path, START)
    assert loaded_games(con) == expected


def test_loading_twice_gives_the_same_rows(con, tmp_path):
    write_day(tmp_path, DAY, game(1), game(2))
    load_day(con, tmp_path, DAY)
    first = snapshot(con)
    load_day(con, tmp_path, DAY)
    assert snapshot(con) == first
    assert all(first.values())


def test_reload_replaces_changed_and_removed_rows(con, tmp_path):
    write_day(tmp_path, DAY, game(1), game(2))
    load_day(con, tmp_path, DAY)
    write_day(tmp_path, DAY, game(1), home_runs=2)
    load_day(con, tmp_path, DAY)
    assert loaded_games(con) == [(1, DAY, DAY)]
    assert con.execute("select max(home_runs) from raw.boxscore_batting").fetchone() == (2,)


def test_failure_partway_through_keeps_the_old_rows(con, tmp_path):
    write_day(tmp_path, DAY, game(1))
    load_day(con, tmp_path, DAY)
    before = snapshot(con)

    # The database rejects the null in the last table, after the other tables were rewritten.
    write_day(tmp_path, DAY, game(1), home_runs=2)
    path = tmp_path / "boxscore" / "1.json"
    box = json.loads(path.read_text())
    box["teams"]["home"]["players"]["b"]["stats"]["pitching"]["outs"] = None
    write(path, box)
    with pytest.raises(duckdb.ConstraintException):
        load_day(con, tmp_path, DAY)
    assert snapshot(con) == before


def test_missing_boxscore_keeps_the_old_rows(con, tmp_path):
    write_day(tmp_path, DAY, game(1))
    load_day(con, tmp_path, DAY)
    before = snapshot(con)
    (tmp_path / "boxscore" / "1.json").unlink()
    with pytest.raises(FileNotFoundError):
        load_day(con, tmp_path, DAY)
    assert snapshot(con) == before


def test_doubleheader_keeps_both_games_and_postponed_is_skipped(con, tmp_path):
    games = (
        game(1, doubleHeader="Y"),
        game(2, doubleHeader="Y", gameNumber=2),
        game(3, coded="D"),
    )
    write_day(tmp_path, DAY, *games)
    load_day(con, tmp_path, DAY)
    assert [row[0] for row in loaded_games(con)] == [1, 2]


def test_warehouse_does_not_get_the_mlb_tables():
    with connect(":memory:") as con:
        create_raw_tables(con)
        tables = con.execute(
            "select table_name from information_schema.tables where table_schema = 'raw'"
        ).fetchall()
    assert not {name for (name,) in tables} & set(TABLES)


def test_day_without_games(con, tmp_path):
    write_day(tmp_path, DAY)
    assert load_day(con, tmp_path, DAY).games == 0


def test_database_file_persists_and_creating_tables_again_keeps_rows(tmp_path):
    db_path = tmp_path / "new_folder" / "test.duckdb"
    write_day(tmp_path, DAY, game(1))
    with connect(db_path) as con:
        create_raw_tables(con, "raw_mlb")
        load_day(con, tmp_path, DAY)
        create_raw_tables(con, "raw_mlb")
    with connect(db_path, read_only=True) as con:
        assert loaded_games(con) == [(1, DAY, DAY)]
