"""Tests for loading Lahman files, using tiny hand-made CSVs."""

import csv

import duckdb
import pytest

from saber import cli
from saber.db import connect, create_raw_tables
from saber.raw_load import LoadError, table_columns
from saber.sources import lahman

BATTER = {"playerID": "testa01", "yearID": 2025, "stint": 1, "teamID": "AAA", "lgID": "AL"}
TEAM = {"yearID": 2025, "lgID": "AL", "teamID": "AAA", "franchID": "AAA", "name": "Testers"}


@pytest.fixture
def con():
    with connect(":memory:") as connection:
        create_raw_tables(connection)
        yield connection


def columns(con, table):
    """The header the real file has: the table's columns, with yearID for season."""
    return ["yearID" if c == "season" else c for c in table_columns(con, table)]


def write_files(con, raw_dir, **rows):
    """Write all five files. `rows` replaces a file's rows, such as Batting=[...]."""
    defaults = {
        "Batting": [BATTER | {"G": 10, "HR": 3}],
        "Pitching": [BATTER | {"IPouts": 19}],
        "Fielding": [BATTER | {"POS": "SS", "G": 10}],
        "Teams": [TEAM | {"W": 1, "L": 0}],
        "People": [{"ID": 1, "playerID": "testa01", "debut": "2025-04-01", "retroID": "testa001"}],
    }
    (raw_dir / "lahman").mkdir(exist_ok=True)
    for t in lahman.TABLES:
        # utf-8-sig starts each file with a byte order mark, as four of the real files do.
        with (raw_dir / "lahman" / t.file).open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, columns(con, t.table))
            writer.writeheader()
            writer.writerows((defaults | rows)[t.file.removesuffix(".csv")])


def snapshot(con):
    return {
        t.table: con.execute(
            f"select * exclude (_loaded_at) from raw.{t.table} order by all"
        ).fetchall()
        for t in lahman.TABLES
    }


def test_values_land_in_the_right_columns_and_blanks_stay_null(con, tmp_path):
    write_files(con, tmp_path)
    assert lahman.load(con, tmp_path, 2025) == {t.table: 1 for t in lahman.TABLES}
    batting = con.execute('select season, playerID, G, HR, "2B" from raw.lahman_batting')
    assert batting.fetchall() == [(2025, "testa01", 10, 3, None)]
    assert con.execute("select season, name, W, L from raw.lahman_teams").fetchall() == [
        (2025, "Testers", 1, 0)
    ]
    people = con.execute("select ID, debut::varchar, finalGame, retroID from raw.lahman_people")
    assert people.fetchall() == [(1, "2025-04-01", None, "testa001")]


def test_only_the_requested_season_is_loaded(con, tmp_path):
    write_files(con, tmp_path, Batting=[BATTER, BATTER | {"yearID": 2024}])
    assert lahman.load(con, tmp_path, 2025)["lahman_batting"] == 1


def test_traded_player_keeps_one_row_per_stint(con, tmp_path):
    write_files(con, tmp_path, Batting=[BATTER, BATTER | {"stint": 2, "teamID": "BBB"}])
    assert lahman.load(con, tmp_path, 2025)["lahman_batting"] == 2


def test_loading_twice_gives_the_same_rows(con, tmp_path):
    write_files(con, tmp_path)
    lahman.load(con, tmp_path, 2025)
    first = snapshot(con)
    lahman.load(con, tmp_path, 2025)
    assert snapshot(con) == first


def test_reload_replaces_changed_rows_and_keeps_other_seasons(con, tmp_path):
    both = {
        name: [row, row | {"yearID": 2024}]
        for name, row in (
            ("Batting", BATTER | {"HR": 3}),
            ("Pitching", BATTER),
            ("Fielding", BATTER | {"POS": "SS"}),
            ("Teams", TEAM),
        )
    }
    write_files(con, tmp_path, **both)
    lahman.load(con, tmp_path, 2024)
    lahman.load(con, tmp_path, 2025)
    write_files(con, tmp_path, Batting=[BATTER | {"HR": 4}])
    lahman.load(con, tmp_path, 2025)
    rows = con.execute("select season, HR from raw.lahman_batting order by season").fetchall()
    assert rows == [(2024, 3), (2025, 4)]


def test_bad_value_in_the_last_file_keeps_the_old_rows(con, tmp_path):
    write_files(con, tmp_path)
    lahman.load(con, tmp_path, 2025)
    before = snapshot(con)
    write_files(
        con,
        tmp_path,
        Batting=[BATTER | {"HR": 99}],
        People=[{"ID": 1, "playerID": "testa01", "debut": "not a date"}],
    )
    with pytest.raises(duckdb.ConversionException):
        lahman.load(con, tmp_path, 2025)
    assert snapshot(con) == before


def test_season_not_in_the_files_is_an_error(con, tmp_path):
    write_files(con, tmp_path)
    with pytest.raises(LoadError, match="no 2026 rows"):
        lahman.load(con, tmp_path, 2026)


def test_missing_column_is_an_error(con, tmp_path):
    write_files(con, tmp_path)
    path = tmp_path / "lahman" / "Batting.csv"
    path.write_text(path.read_text(encoding="utf-8-sig").replace("GIDP", "Other"))
    with pytest.raises(LoadError, match="Batting.csv is missing column GIDP"):
        lahman.load(con, tmp_path, 2025)


def test_cli_load(con, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("SABER_DB_PATH", raising=False)
    assert cli.main(["load", "--source", "lahman"]) == 1
    assert lahman.DOWNLOAD_PAGE in capsys.readouterr().err

    (tmp_path / "raw").mkdir()
    write_files(con, tmp_path / "raw")
    assert cli.main(["load", "--source", "lahman", "--season", "2025"]) == 0
    out = capsys.readouterr().out
    assert "raw.lahman_teams  1 rows" in out
    assert "analytics.fct_team_season  1 rows" in out  # load runs the transforms
