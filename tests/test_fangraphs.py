"""Tests for the FanGraphs fetch and load. Every file is hand-made; nothing uses the network."""

import csv
import json

import duckdb
import httpx
import pytest

from saber import cli
from saber.db import connect, create_raw_tables
from saber.download import FetchError, PoliteClient
from saber.raw_load import LoadError, table_columns
from saber.sources import fangraphs


def page(rows, total, **query):
    """Build a page the way FanGraphs does: the query it ran and its rows, inside a script tag."""
    entry = {
        "queryKey": [fangraphs.QUERY_NAME, query],
        "state": {"data": {"data": rows, "totalCount": total}},
    }
    other = {"queryKey": ["useSplits"], "state": {"data": []}}
    data = {"props": {"pageProps": {"dehydratedState": {"queries": [other, entry]}}}}
    tag = '<script id="__NEXT_DATA__" type="application/json">'
    return f"<html>{tag}{json.dumps(data)}</script></html>"


def fake_fangraphs(request, total=3, overrides=None):
    """Serve `total` made-up players, split into pages as the request asks."""
    query = dict(request.url.params) | (overrides or {})
    size, number = int(query["pageitems"]), int(query["pagenum"])
    players = [
        {"playerid": i, "PlayerName": f'Player "{i}", Jr.', "WAR": 1.23456789, "CFraming": None}
        for i in range(total)
    ]
    rows = players[(number - 1) * size : number * size]
    return httpx.Response(200, text=page(rows, total, **query))


def make_client(handler=fake_fangraphs):
    return PoliteClient(
        transport=httpx.MockTransport(handler), sleep=lambda _: None, clock=lambda: 0.0
    )


def fetch(client, raw_dir, **kwargs):
    return fangraphs.fetch(client, raw_dir, 2025, log=lambda _: None, **kwargs)


def test_fetch_reads_every_page_and_rerun_makes_no_requests(tmp_path):
    client = make_client(lambda request: fake_fangraphs(request, total=250))
    assert fetch(client, tmp_path).downloaded == 2
    assert client.request_count == 6  # three pages each for batting and pitching

    path = fangraphs.season_file(tmp_path, 2025, "batting")
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [row["playerid"] for row in rows] == [str(i) for i in range(250)]
    expected = {"playerid": "0", "PlayerName": 'Player "0", Jr.', "WAR": "1.23456789"}
    assert rows[0] == expected | {"CFraming": ""}  # missing stays blank, never 0

    client = make_client()
    result = fetch(client, tmp_path)
    assert (result.downloaded, result.cached, client.request_count) == (0, 2, 0)


def test_an_exact_multiple_of_the_page_size_needs_no_extra_page(tmp_path):
    client = make_client(lambda request: fake_fangraphs(request, total=100))
    fetch(client, tmp_path)
    assert client.request_count == 2


def test_requests_follow_robots_txt(tmp_path):
    sizes = []

    def handler(request):
        sizes.append(request.url.params["pageitems"])
        return fake_fangraphs(request)

    fetch(make_client(handler), tmp_path)
    assert set(sizes) == {"100"}  # robots.txt forbids the "all rows" size, 2000000000


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(403), "HTTP 403"),
        (httpx.Response(200, text="<html>Are you human?</html>"), "may be blocking scripts"),
    ],
)
def test_a_block_stops_at_once_and_keeps_the_old_file(response, message, tmp_path):
    path = fangraphs.season_file(tmp_path, 2025, "batting")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"old")
    client = make_client(lambda _: response)
    with pytest.raises(FetchError, match=message):
        fetch(client, tmp_path, refresh=True)
    assert client.request_count == 1
    assert path.read_bytes() == b"old"


def test_an_ignored_setting_is_an_error(tmp_path):
    client = make_client(lambda request: fake_fangraphs(request, overrides={"season": "2024"}))
    with pytest.raises(FetchError, match="season=2024, not season=2025"):
        fetch(client, tmp_path)


def test_a_changed_layout_is_an_error(tmp_path):
    body = '<script id="__NEXT_DATA__">{"props": {}}</script>'
    with pytest.raises(FetchError, match="changed its page layout"):
        fetch(make_client(lambda _: httpx.Response(200, text=body)), tmp_path)


def repeated_player(request):
    query = dict(request.url.params)
    return httpx.Response(200, text=page([{"playerid": 1}, {"playerid": 1}], 2, **query))


def no_players(request):
    return fake_fangraphs(request, total=0)


@pytest.mark.parametrize("handler", [repeated_player, no_players])
def test_an_incomplete_leaderboard_is_not_cached(handler, tmp_path):
    with pytest.raises(FetchError, match="expected"):
        fetch(make_client(handler), tmp_path)
    assert not list(tmp_path.rglob("*.csv"))


def test_cli_can_fetch_fangraphs_alone(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(cli, "PoliteClient", make_client)
    assert cli.main(["fetch", "--source", "fangraphs"]) == 0
    assert "2 files downloaded" in capsys.readouterr().out


@pytest.fixture
def con():
    with connect(":memory:") as connection:
        create_raw_tables(connection)
        yield connection


def write_files(con, raw_dir, season=2025, **values):
    """Write both leaderboards with one player each, plus a column we don't load."""
    for table in fangraphs.STATS:
        path = fangraphs.season_file(raw_dir, season, table)
        path.parent.mkdir(parents=True, exist_ok=True)
        header = [c for c in table_columns(con, f"fangraphs_{table}") if c != "season"]
        row = {"Season": season, "playerid": 7, "WAR": 1.25} | values
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, [*header, "Season", "Pull%"], extrasaction="ignore")
            writer.writeheader()
            writer.writerow(row)


def snapshot(con):
    return [
        con.execute(f"select * exclude (_loaded_at) from raw.fangraphs_{t} order by all").fetchall()
        for t in fangraphs.STATS
    ]


def test_load_keeps_blanks_null(con, tmp_path):
    write_files(con, tmp_path, **{"wRC+": 120.5})
    assert fangraphs.load(con, tmp_path, 2025) == {"fangraphs_batting": 1, "fangraphs_pitching": 1}
    query = 'select season, playerid, "WAR", "wRC+", "wOBA", "HR" from raw.fangraphs_batting'
    assert con.execute(query).fetchall() == [(2025, "7", 1.25, 120.5, None, None)]


def test_loading_twice_gives_the_same_rows_and_keeps_other_seasons(con, tmp_path):
    for season in (2024, 2025):
        write_files(con, tmp_path, season)
        fangraphs.load(con, tmp_path, season)
    first = snapshot(con)
    fangraphs.load(con, tmp_path, 2025)
    assert snapshot(con) == first
    assert [len(rows) for rows in first] == [2, 2]


def test_a_bad_value_in_the_last_file_keeps_the_old_rows(con, tmp_path):
    write_files(con, tmp_path)
    fangraphs.load(con, tmp_path, 2025)
    before = snapshot(con)
    write_files(con, tmp_path, WAR=9, FIP="x")  # only the pitching file has FIP
    with pytest.raises(duckdb.ConversionException):
        fangraphs.load(con, tmp_path, 2025)
    assert snapshot(con) == before


def test_load_needs_both_files_for_the_right_season(con, tmp_path):
    with pytest.raises(LoadError, match="saber fetch --source fangraphs --season 2025"):
        fangraphs.load(con, tmp_path, 2025)
    write_files(con, tmp_path, Season=2024)
    with pytest.raises(LoadError, match="no 2025 rows"):
        fangraphs.load(con, tmp_path, 2025)
