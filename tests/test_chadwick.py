"""Tests for loading the Chadwick Register, using tiny hand-made files."""

import csv

import duckdb
import pytest

from saber import cli
from saber.db import connect, create_raw_tables
from saber.raw_load import LoadError, table_columns
from saber.sources import chadwick


@pytest.fixture
def con():
    with connect(":memory:") as connection:
        create_raw_tables(connection)
        yield connection


def write_files(con, raw_dir, header=None, **changes):
    """Write all 16 files with one person each. `changes` edits the person in people-a.csv."""
    header = header or list(table_columns(con, "chadwick_people"))
    for part, file in zip(chadwick.PARTS, chadwick.people_files(raw_dir), strict=True):
        person = {"key_person": f"{part}0000000", "key_uuid": f"{part}-uuid"}
        file.path.parent.mkdir(parents=True, exist_ok=True)
        with file.path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, header)
            writer.writeheader()
            writer.writerow(person | (changes if part == "a" else {}))


def people(con):
    return con.execute("select * exclude (_loaded_at) from raw.chadwick_people order by 1")


def test_all_files_load_and_blanks_stay_null(con, tmp_path):
    ids = {"key_retro": "testa001", "key_mlbam": 123, "key_fangraphs": "45"}
    write_files(con, tmp_path, **ids)
    assert chadwick.load(con, tmp_path, 2025) == {"chadwick_people": 16}
    row = con.execute(
        "select key_retro, key_mlbam, key_fangraphs, key_bbref from raw.chadwick_people "
        "where key_person = 'a0000000'"
    ).fetchone()
    assert row == ("testa001", 123, "45", None)


def test_quoted_comma_in_a_later_file_does_not_shift_columns(con, tmp_path):
    """The first files have no quotes, so DuckDB used to guess that quotes are plain text."""
    write_files(con, tmp_path, key_bbref_minors="testa000jr,", name_last="Testa")
    chadwick.load(con, tmp_path, 2025)
    row = con.execute(
        "select key_bbref_minors, key_fangraphs, name_last from raw.chadwick_people "
        "where key_person = 'a0000000'"
    ).fetchone()
    assert row == ("testa000jr,", None, "Testa")


def test_loading_again_replaces_the_whole_register(con, tmp_path):
    write_files(con, tmp_path, name_last="Old")
    chadwick.load(con, tmp_path, 2025)
    first = people(con).fetchall()
    chadwick.load(con, tmp_path, 2025)
    assert people(con).fetchall() == first
    write_files(con, tmp_path, name_last="New", key_person="a1111111")
    assert chadwick.load(con, tmp_path, 2025) == {"chadwick_people": 16}
    names = con.execute("select name_last from raw.chadwick_people where name_last is not null")
    assert names.fetchall() == [("New",)]


def test_failed_reload_keeps_the_old_rows_and_the_key(con, tmp_path):
    write_files(con, tmp_path)
    chadwick.load(con, tmp_path, 2025)
    before = people(con).fetchall()
    write_files(con, tmp_path, key_person="b0000000")  # the same person as in people-b.csv
    with pytest.raises(duckdb.ConstraintException):
        chadwick.load(con, tmp_path, 2025)
    assert people(con).fetchall() == before


def test_an_older_edition_loads_from_the_history_folder(con, tmp_path):
    write_files(con, tmp_path, name_last="Old")
    (tmp_path / "chadwick_history").mkdir()
    (tmp_path / "chadwick").rename(tmp_path / "chadwick_history" / "2026-07-01")
    write_files(con, tmp_path, name_last="New")
    chadwick.load(con, tmp_path, 2026, "2026-07-01")
    names = con.execute("select name_last from raw.chadwick_people where name_last is not null")
    assert names.fetchall() == [("Old",)]


@pytest.mark.parametrize("column", ["key_mlbam", "key_retro"])
def test_an_id_with_two_links_stops_the_load(con, tmp_path, column):
    write_files(con, tmp_path, **{column: "7"})
    chadwick.load(con, tmp_path, 2025)
    before = people(con).fetchall()
    path = tmp_path / "chadwick" / "people-b.csv"
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        rows, header = list(reader), reader.fieldnames
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, header)
        writer.writeheader()
        writer.writerows(row | {column: "7"} for row in rows)
    with pytest.raises(LoadError, match="ID 7"):
        chadwick.load(con, tmp_path, 2025)
    assert people(con).fetchall() == before


def test_missing_file_is_an_error(con, tmp_path):
    write_files(con, tmp_path)
    (tmp_path / "chadwick" / "people-f.csv").unlink()
    with pytest.raises(LoadError, match="missing people-f.csv. Run `saber fetch`"):
        chadwick.load(con, tmp_path, 2025)


def test_files_with_different_columns_are_an_error(con, tmp_path):
    """Columns are read by position after the first file, so a new order would mix up values."""
    write_files(con, tmp_path)
    chadwick.load(con, tmp_path, 2025)
    before = people(con).fetchall()
    path = tmp_path / "chadwick" / "people-f.csv"
    path.write_text(path.read_text().replace("key_mlbam,key_retro", "key_retro,key_mlbam"))
    with pytest.raises(LoadError, match="people-f.csv has different columns from people-0.csv"):
        chadwick.load(con, tmp_path, 2025)
    assert people(con).fetchall() == before


def test_cli_reports_a_database_it_cannot_open(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SABER_DB_PATH", str(tmp_path))  # a folder, so DuckDB can't open it
    assert cli.main(["load"]) == 1
    assert "can't open the database" in capsys.readouterr().err


def test_cli_loads_chadwick(con, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("SABER_DB_PATH", raising=False)
    write_files(con, tmp_path / "raw")
    assert cli.main(["load", "--source", "chadwick"]) == 0
    assert "raw.chadwick_people  16 rows" in capsys.readouterr().out
