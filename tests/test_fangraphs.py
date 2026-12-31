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


def guts_page(rows, **query):
    """Build a constants or park factor page, whose data is a plain list."""
    entry = {"queryKey": [fangraphs.GUTS_QUERY_NAME, query], "state": {"data": rows}}
    data = {"props": {"pageProps": {"dehydratedState": {"queries": [entry]}}}}
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'


def fake_guts(query):
    """Serve made-up constants for every season, or park factors for the season asked."""
    if query["type"] == "cn":
        rows = [{"Season": season, "wOBA": 0.3, "R/W": 9.5} for season in (2026, 2025, 2024)]
        return httpx.Response(200, text=guts_page(rows, season=2025, type="cn", teamid=0))
    season = int(query["season"])
    rows = [{"Season": season, "Team": t, "Basic (5yr)": 101.25} for t in ("Reds", "Cubs")]
    return httpx.Response(200, text=guts_page(rows, **query))


def fake_fangraphs(request, total=3, overrides=None):
    """Serve `total` made-up players, split into pages as the request asks, or a Guts page."""
    query = dict(request.url.params) | (overrides or {})
    if request.url.path == "/tools/guts":
        return fake_guts(query)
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
    assert fetch(client, tmp_path).downloaded == 4
    # Three pages each for batting and pitching, then the constants and the park factors.
    assert client.request_count == 8

    path = fangraphs.season_file(tmp_path, 2025, "batting")
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [row["playerid"] for row in rows] == [str(i) for i in range(250)]
    expected = {"playerid": "0", "PlayerName": 'Player "0", Jr.', "WAR": "1.23456789"}
    assert rows[0] == expected | {"CFraming": ""}  # missing stays blank, never 0

    client = make_client()
    result = fetch(client, tmp_path)
    assert (result.downloaded, result.cached, client.request_count) == (0, 4, 0)


def test_an_exact_multiple_of_the_page_size_needs_no_extra_page(tmp_path):
    client = make_client(lambda request: fake_fangraphs(request, total=100))
    fetch(client, tmp_path)
    assert client.request_count == 4  # one page per file


def test_requests_follow_robots_txt(tmp_path):
    sizes = []

    def handler(request):
        if "pageitems" in request.url.params:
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


def cached_rows(raw_dir, season, table):
    path = fangraphs.season_file(raw_dir, season, table)
    with path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def test_constants_keep_only_the_season_asked_for(tmp_path):
    """The page lists every season, whichever one is asked for."""
    fangraphs.fetch(make_client(), tmp_path, 2024, log=lambda _: None)
    assert cached_rows(tmp_path, 2024, "constants") == [
        {"Season": "2024", "wOBA": "0.3", "R/W": "9.5"}
    ]
    teams = [row["Team"] for row in cached_rows(tmp_path, 2024, "park_factors")]
    assert teams == ["Reds", "Cubs"]


def test_a_season_without_constants_is_an_error(tmp_path):
    with pytest.raises(FetchError, match="2023 constants: got 0 rows"):
        fangraphs.fetch(make_client(), tmp_path, 2023, log=lambda _: None)
    assert not fangraphs.season_file(tmp_path, 2023, "constants").exists()


@pytest.mark.parametrize(
    ("teams", "answered", "message"),
    [
        (["Reds"], {"season": 2024}, "season=2024, not season=2025"),
        (["Reds", "Reds"], {}, "got 2 rows for 1 keys"),
        ([], {}, "got 0 rows"),
    ],
)
def test_bad_park_factors_are_not_cached(teams, answered, message, tmp_path):
    def handler(request):
        query = dict(request.url.params)
        if query.get("type") != "pf":
            return fake_fangraphs(request)
        rows = [{"Season": 2025, "Team": team, "Basic (5yr)": 100} for team in teams]
        return httpx.Response(200, text=guts_page(rows, **(query | answered)))

    with pytest.raises(FetchError, match=message):
        fetch(make_client(handler), tmp_path)
    assert not fangraphs.season_file(tmp_path, 2025, "park_factors").exists()


def test_cli_can_fetch_fangraphs_alone(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(cli, "PoliteClient", make_client)
    assert cli.main(["fetch", "--source", "fangraphs"]) == 0
    assert "4 files downloaded" in capsys.readouterr().out


@pytest.fixture
def con():
    with connect(":memory:") as connection:
        create_raw_tables(connection)
        yield connection


def write_files(con, raw_dir, season=2025, **values):
    """Write every file with one row each, plus a column we don't load."""
    for table in fangraphs.TABLES:
        path = fangraphs.season_file(raw_dir, season, table)
        path.parent.mkdir(parents=True, exist_ok=True)
        header = [c for c in table_columns(con, f"fangraphs_{table}") if c != "season"]
        row = {"Season": season, "playerid": 7, "Team": "Reds", "WAR": 1.25} | values
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, [*header, "Season", "Pull%"], extrasaction="ignore")
            writer.writeheader()
            writer.writerow(row)


def snapshot(con):
    return [
        con.execute(f"select * exclude (_loaded_at) from raw.fangraphs_{t} order by all").fetchall()
        for t in fangraphs.TABLES
    ]


def test_load_keeps_blanks_null(con, tmp_path):
    write_files(con, tmp_path, **{"wRC+": 120.5})
    assert fangraphs.load(con, tmp_path, 2025) == {
        "fangraphs_batting": 1,
        "fangraphs_pitching": 1,
        "fangraphs_constants": 1,
        "fangraphs_park_factors": 1,
    }
    query = 'select season, playerid, "WAR", "wRC+", "wOBA", "HR" from raw.fangraphs_batting'
    assert con.execute(query).fetchall() == [(2025, "7", 1.25, 120.5, None, None)]


def test_loading_twice_gives_the_same_rows_and_keeps_other_seasons(con, tmp_path):
    for season in (2024, 2025):
        write_files(con, tmp_path, season)
        fangraphs.load(con, tmp_path, season)
    first = snapshot(con)
    fangraphs.load(con, tmp_path, 2025)
    assert snapshot(con) == first
    assert [len(rows) for rows in first] == [2, 2, 2, 2]


def test_a_bad_value_in_a_later_file_keeps_the_old_rows(con, tmp_path):
    write_files(con, tmp_path)
    fangraphs.load(con, tmp_path, 2025)
    before = snapshot(con)
    write_files(con, tmp_path, WAR=9, FIP="x")  # only the pitching file has FIP
    with pytest.raises(duckdb.ConversionException):
        fangraphs.load(con, tmp_path, 2025)
    assert snapshot(con) == before


def test_load_needs_every_file_for_the_right_season(con, tmp_path):
    with pytest.raises(LoadError, match="saber fetch --source fangraphs --season 2025"):
        fangraphs.load(con, tmp_path, 2025)
    write_files(con, tmp_path, Season=2024)
    with pytest.raises(LoadError, match="no 2025 rows"):
        fangraphs.load(con, tmp_path, 2025)


def test_constants_load_without_the_player_leaderboards(con, tmp_path):
    """A season in progress uses last season's constants, and never needs its leaderboards."""
    write_files(con, tmp_path)
    for table in fangraphs.STATS:
        fangraphs.season_file(tmp_path, 2025, table).unlink()
    loaded = {"fangraphs_constants": 1, "fangraphs_park_factors": 1}
    assert fangraphs.load_constants(con, tmp_path, 2025) == loaded
    first = snapshot(con)
    assert fangraphs.load_constants(con, tmp_path, 2025) == loaded
    assert snapshot(con) == first
    assert [len(rows) for rows in first] == [0, 0, 1, 1]
    with pytest.raises(LoadError, match="is missing"):
        fangraphs.load_constants(con, tmp_path, 2024)
