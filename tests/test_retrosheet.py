"""Tests for loading Retrosheet files, using a tiny hand-made zip."""

import csv
import io
import zipfile
from datetime import date

import duckdb
import pytest

from saber import cli
from saber.db import connect, create_raw_tables
from saber.raw_load import LoadError, table_columns
from saber.sources import retrosheet

GID = "AAA202505010"
KEYS = {"gid": GID, "team": "AAA", "stattype": "value", "gametype": "regular", "date": "20250501"}
GAME = KEYS | {"visteam": "BBB", "hometeam": "AAA", "season": 2025}
BATTER = KEYS | {"id": "testa001", "b_hr": 1}
PITCHER = KEYS | {"id": "testp001", "p_ipouts": 19, "p_w": 2, "p_wp": 1}
PLAY = KEYS | {"pn": 1, "event": "S7/L7.1-3", "inning": 1, "top_bot": 0, "batteam": "BBB"}
PLAY |= {"pitteam": "AAA", "batter": "testa001", "pitcher": "testp001", "count": "01"}


@pytest.fixture
def con():
    with connect(":memory:") as connection:
        create_raw_tables(connection)
        yield connection


def write_zip(con, raw_dir, season=2025, **rows):
    """Write a season zip. `rows` replaces a file's rows, such as batting=[...]."""
    rows = {
        "gameinfo": [GAME],
        "teamstats": [KEYS | {"win": 1}],
        "batting": [BATTER],
        "pitching": [PITCHER],
        "plays": [PLAY],
    } | rows
    path = retrosheet.season_zip(raw_dir, season).path
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name in retrosheet.TABLES:
            header = list(table_columns(con, f"retrosheet_{name}"))
            if name != "gameinfo":  # the only real file with a season column
                header.remove("season")
            text = io.StringIO()
            writer = csv.DictWriter(text, header, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows[name])
            archive.writestr(f"{season}{name}.csv", text.getvalue())


def snapshot(con):
    return {
        name: con.execute(
            f"select * exclude (_loaded_at) from raw.retrosheet_{name} order by all"
        ).fetchall()
        for name in retrosheet.TABLES
    }


def test_values_land_in_the_right_columns_and_blanks_stay_null(con, tmp_path):
    write_zip(con, tmp_path)
    counts = retrosheet.load(con, tmp_path, 2025)
    assert counts == {f"retrosheet_{name}": 1 for name in retrosheet.TABLES}
    games = con.execute("select gid, season, date, suspend from raw.retrosheet_gameinfo")
    assert games.fetchall() == [(GID, 2025, date(2025, 5, 1), None)]
    batting = con.execute("select season, date, id, b_hr, b_h from raw.retrosheet_batting")
    assert batting.fetchall() == [(2025, date(2025, 5, 1), "testa001", 1, None)]
    pitching = con.execute("select p_ipouts, p_w, p_wp, save from raw.retrosheet_pitching")
    assert pitching.fetchall() == [(19, 2, 1, None)]


def test_plays_keep_their_order_and_text(con, tmp_path):
    second = PLAY | {"pn": 2, "event": "NP", "hr": 0}
    write_zip(con, tmp_path, plays=[PLAY, second])
    retrosheet.load(con, tmp_path, 2025)
    query = 'select season, gid, pn, event, "count", hr from raw.retrosheet_plays order by pn'
    # The count stays text: "01" is no balls and one strike, not the number 1.
    assert con.execute(query).fetchall() == [
        (2025, GID, 1, "S7/L7.1-3", "01", None),
        (2025, GID, 2, "NP", "01", 0),
    ]


def test_all_stat_types_and_game_types_are_kept(con, tmp_path):
    lines = [BATTER, BATTER | {"stattype": "official"}, BATTER | {"gid": "X", "gametype": "lcs"}]
    write_zip(con, tmp_path, batting=lines)
    assert retrosheet.load(con, tmp_path, 2025)["retrosheet_batting"] == 3


def test_player_can_appear_for_both_teams_in_one_game(con, tmp_path):
    # A player traded while a game was suspended can finish it for the other team.
    write_zip(con, tmp_path, batting=[BATTER, BATTER | {"team": "BBB"}])
    assert retrosheet.load(con, tmp_path, 2025)["retrosheet_batting"] == 2


def test_doubleheader_keeps_both_games(con, tmp_path):
    write_zip(con, tmp_path, gameinfo=[GAME | {"gid": f"AAA20250501{n}"} for n in (1, 2)])
    assert retrosheet.load(con, tmp_path, 2025)["retrosheet_gameinfo"] == 2


def test_loading_twice_gives_the_same_rows_and_keeps_other_seasons(con, tmp_path):
    old = {"gid": "AAA202405010", "date": "20240501"}
    write_zip(
        con,
        tmp_path,
        2024,
        gameinfo=[GAME | old | {"season": 2024}],
        teamstats=[KEYS | old],
        batting=[BATTER | old],
        pitching=[PITCHER | old],
        plays=[PLAY | old],
    )
    write_zip(con, tmp_path)
    retrosheet.load(con, tmp_path, 2024)
    retrosheet.load(con, tmp_path, 2025)
    first = snapshot(con)
    retrosheet.load(con, tmp_path, 2025)
    assert snapshot(con) == first
    assert all(len(rows) == 2 for rows in first.values())


def test_bad_value_in_the_last_file_keeps_the_old_rows(con, tmp_path):
    write_zip(con, tmp_path)
    retrosheet.load(con, tmp_path, 2025)
    before = snapshot(con)
    write_zip(con, tmp_path, batting=[BATTER | {"b_hr": 9}], pitching=[PITCHER | {"p_k": "x"}])
    with pytest.raises(duckdb.ConversionException):
        retrosheet.load(con, tmp_path, 2025)
    assert snapshot(con) == before


def test_missing_or_damaged_zip_is_an_error(con, tmp_path):
    with pytest.raises(LoadError, match="saber fetch --season 2025"):
        retrosheet.load(con, tmp_path, 2025)
    path = retrosheet.season_zip(tmp_path, 2025).path
    path.parent.mkdir(parents=True)
    path.write_bytes(b"not a zip")
    with pytest.raises(LoadError, match="not a valid zip"):
        retrosheet.load(con, tmp_path, 2025)


def test_cli_loads_one_source(con, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("SABER_DB_PATH", raising=False)
    write_zip(con, tmp_path / "raw")
    assert cli.main(["load", "--source", "retrosheet"]) == 0
    assert "raw.retrosheet_batting  1 rows" in capsys.readouterr().out
