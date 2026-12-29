"""Tests for Savant's fielding and baserunning files. Every response is hand-made."""

from datetime import date

import httpx
import pytest

from saber.db import connect, create_raw_tables
from saber.download import FetchError, PoliteClient
from saber.raw_load import LoadError
from saber.sources import savant_fielding

DAY = date(2025, 5, 1)


def fielding_csv(outs=27, skip=(), extra=""):
    """A day on which players 102 to 109 played positions 2 to 9."""
    lines = [
        '"name","id","position","range_runs","arm_runs","throwing_runs","blocking_runs",'
        '"outs_total"'
    ]
    lines += [f'"Doe, Jo",{100 + p},{p},0.5,,,,{outs}' for p in range(2, 10) if p not in skip]
    return b"\xef\xbb\xbf" + ("\n".join(lines) + "\n" + extra).encode()


def baserunning_csv(season=2025, runners=600):
    lines = ['"player_id","start_year","end_year","runner_runs_XB"']
    lines += [f"{number},{season},{season},1.5" for number in range(runners)]
    return "\n".join(lines).encode()


def fake_savant_fielding(request):
    if "baserunning" in request.url.path:
        return httpx.Response(200, content=baserunning_csv())
    off_day = request.url.params["dateStart"] == "2025-03-20"
    return httpx.Response(200, content=fielding_csv(skip=range(2, 10) if off_day else ()))


def make_client(handler=fake_savant_fielding):
    return PoliteClient(
        transport=httpx.MockTransport(handler), sleep=lambda _: None, clock=lambda: 0.0
    )


def fetch(client, raw_dir, season=2025):
    return savant_fielding.fetch(client, raw_dir, season, log=lambda _: None)


def test_fetch_gets_one_file_per_day_and_a_rerun_makes_no_requests(tmp_path):
    queries = []

    def handler(request):
        queries.append(dict(request.url.params))
        return fake_savant_fielding(request)

    assert fetch(make_client(handler), tmp_path).downloaded == 196  # 195 days and baserunning
    days = [q for q in queries if "dateStart" in q]
    assert all(q["dateStart"] == q["dateEnd"] and q["groupBy"] == "position" for q in days)
    assert {q["gameType"] for q in days} == {"Regular"}
    client = make_client()
    assert (fetch(client, tmp_path).cached, client.request_count) == (196, 0)


@pytest.mark.parametrize(
    "response", [httpx.Response(200, text="<html>Are you human?"), httpx.Response(403)]
)
def test_a_block_stops_at_once_without_retrying(response, tmp_path):
    client = make_client(lambda _: response)
    with pytest.raises(FetchError):
        fetch(client, tmp_path)
    assert client.request_count == 1
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


@pytest.mark.parametrize(
    ("body", "problem"),
    [
        (fielding_csv(skip=(9,)), "rows are missing"),
        (fielding_csv(extra='"Roe, Al",200,5,0,,,,3'), "rows are missing"),
        (fielding_csv(extra='"Doe, Jo",105,5,0,,,,0'), "repeated"),
    ],
)
def test_incomplete_days_are_refused(body, problem):
    with pytest.raises(FetchError, match=problem):
        savant_fielding.count_fielders(body, DAY)


def test_a_day_without_games_is_empty_and_another_seasons_running_is_refused():
    assert savant_fielding.count_fielders(fielding_csv(skip=range(2, 10)), DAY) == 0
    with pytest.raises(FetchError, match="another season"):
        savant_fielding.count_runners(baserunning_csv(2024), 2025)


def test_a_file_with_only_the_qualified_runners_is_refused():
    """Regression: asking for a minimum of 0 gave 253 of 2025's 631 runners."""
    with pytest.raises(FetchError, match="only 253 runners"):
        savant_fielding.count_runners(baserunning_csv(runners=253), 2025)


def test_other_seasons_are_refused(tmp_path):
    client = make_client()
    with pytest.raises(FetchError, match="2024"):
        fetch(client, tmp_path, season=2024)
    assert client.request_count == 0


def test_load_takes_the_date_from_the_file_name_and_repeats_safely(tmp_path):
    fetch(make_client(), tmp_path)
    with connect(":memory:") as con:
        create_raw_tables(con)
        for _ in range(2):
            counts = savant_fielding.load(con, tmp_path, 2025)
            assert counts == {"savant_fielding": 194 * 8, "savant_baserunning": 600}
        query = """
            select season, id, range_runs, arm_runs, outs_total from raw.savant_fielding
            where game_date = '2025-05-01' and position = 6
        """
        assert con.execute(query).fetchall() == [(2025, 106, 0.5, None, 27)]
        savant_fielding.day_file(tmp_path, DAY).unlink()
        with pytest.raises(LoadError, match="2025-05-01"):
            savant_fielding.load(con, tmp_path, 2025)
        assert con.execute("select count(*) from raw.savant_fielding").fetchall() == [(1552,)]
