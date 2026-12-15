"""M1 ingestion tests. Every response is hand-made; nothing here touches the network."""

import json
from datetime import date

import httpx
import pytest

from saber.cli import main
from saber.download import MAX_ATTEMPTS, FetchError
from saber.ingest.backfill import backfill, final_games
from saber.ingest.client import StatsApiClient


class FakeTime:
    """A clock that only moves when something sleeps."""

    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def make_client(handler, fake_time=None):
    t = fake_time or FakeTime()
    return StatsApiClient(
        transport=httpx.MockTransport(handler), sleep=t.sleep, clock=lambda: t.now
    )


def game(pk, official, coded="F"):
    # Postponed ("D") games really do report abstractGameState "Final".
    return {
        "gamePk": pk,
        "officialDate": official,
        "status": {"codedGameState": coded, "abstractGameState": "Final"},
    }


def schedule(day, *games):
    return {"dates": [{"date": day, "games": list(games)}] if games else []}


# --- which games count on a day ---


def pks(schedule, day):
    return [g["gamePk"] for g in final_games(schedule, day)]


def test_doubleheader_keeps_both_games():
    s = schedule("2025-05-01", game(1, "2025-05-01"), game(2, "2025-05-01"))
    assert pks(s, date(2025, 5, 1)) == [1, 2]


def test_postponed_game_is_skipped_even_though_abstract_state_is_final():
    # The second game was made up later the same day, so officialDate alone can't rule it out.
    s = schedule("2025-05-01", game(1, "2025-07-01", "D"), game(2, "2025-05-01", "D"))
    assert pks(s, date(2025, 5, 1)) == []


def test_suspended_game_counts_once_on_its_official_date():
    g = game(1, "2025-05-19")
    assert pks(schedule("2025-05-19", g), date(2025, 5, 19)) == [1]
    assert pks(schedule("2025-05-21", g), date(2025, 5, 21)) == []


def test_day_without_games():
    assert pks(schedule("2025-07-15"), date(2025, 7, 15)) == []


# --- backfill and cache ---


def fake_api(request):
    if request.url.path.endswith("/schedule"):
        day = request.url.params["date"]
        pk = int(day.replace("-", ""))
        return httpx.Response(200, json=schedule(day, game(pk, day)))
    return httpx.Response(200, json={"teams": {}})


def test_backfill_writes_files_and_rerun_makes_no_requests(tmp_path):
    days = (date(2025, 4, 1), date(2025, 4, 2))
    first = backfill(make_client(fake_api), tmp_path, *days, log=lambda _: None)
    assert (first.days, first.games, first.downloaded, first.cached) == (2, 2, 4, 0)
    files = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()}
    assert files == {
        "schedule/2025-04-01.json",
        "schedule/2025-04-02.json",
        "boxscore/20250401.json",
        "boxscore/20250402.json",
    }

    client = make_client(fake_api)
    second = backfill(client, tmp_path, *days, log=lambda _: None)
    assert client.request_count == 0
    assert (second.games, second.downloaded, second.cached) == (2, 0, 4)


def test_backfill_resumes_after_a_failure(tmp_path):
    def broken_boxscore(request):
        if request.url.path.endswith("/boxscore"):
            return httpx.Response(404)
        return fake_api(request)

    day = date(2025, 4, 1)
    with pytest.raises(FetchError):
        backfill(make_client(broken_boxscore), tmp_path, day, day, log=lambda _: None)
    assert not list(tmp_path.rglob("boxscore/*"))

    resumed = backfill(make_client(fake_api), tmp_path, day, day, log=lambda _: None)
    assert (resumed.downloaded, resumed.cached) == (1, 1)


# --- client behaviour ---


def test_requests_are_spaced_one_second_apart():
    t = FakeTime()
    client = make_client(lambda _: httpx.Response(200, json={}), t)
    for _ in range(3):
        client.get("schedule")
    assert t.sleeps == [1.0, 1.0]


@pytest.mark.parametrize(
    "bad", [httpx.Response(503), httpx.Response(429), httpx.Response(200, text="<html>")]
)
def test_retries_then_succeeds(bad):
    responses = iter([bad, httpx.Response(200, json={"ok": True})])
    client = make_client(lambda _: next(responses))
    assert json.loads(client.get("schedule")) == {"ok": True}
    assert client.request_count == 2


def test_network_errors_are_retried_with_growing_waits_then_give_up():
    def down(request):
        raise httpx.ConnectError("no route", request=request)

    t = FakeTime()
    client = make_client(down, t)
    with pytest.raises(FetchError, match="after 5 attempts"):
        client.get("schedule")
    assert client.request_count == MAX_ATTEMPTS
    assert t.sleeps == [1.0, 2.0, 4.0, 8.0]


def test_retry_after_header_is_honoured():
    responses = iter(
        [httpx.Response(429, headers={"Retry-After": "20"}), httpx.Response(200, json={})]
    )
    t = FakeTime()
    make_client(lambda _: next(responses), t).get("schedule")
    assert t.sleeps == [20.0]


def test_client_errors_are_not_retried():
    client = make_client(lambda _: httpx.Response(404))
    with pytest.raises(FetchError, match="404"):
        client.get("schedule")
    assert client.request_count == 1


# --- CLI ---


@pytest.mark.parametrize(
    "argv",
    [
        ["--start", "2025-03-01"],
        ["--end", "2025-10-05"],
        ["--start", "2025-05-02", "--end", "2025-05-01"],
    ],
)
def test_cli_backfill_rejects_bad_ranges(argv, capsys):
    assert main(["backfill", *argv]) == 2
    assert "error" in capsys.readouterr().err
