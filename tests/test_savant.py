"""Tests for fetching Savant pitches. Every response is hand-made; nothing touches the network."""

from datetime import date, timedelta

import httpx
import pytest

from saber.config import SEASON_END, SEASON_START
from saber.download import FetchError, PoliteClient
from saber.sources import savant

START, END = date(2025, 5, 1), date(2025, 5, 5)
COLUMNS = sorted(savant.REQUIRED)


def pitches_csv(*rows):
    """Build a CSV of pitches. Each row gives the fields that differ from the first pitch."""
    first = {"game_pk": 1, "at_bat_number": 1, "pitch_number": 1, "game_type": "R"}
    lines = [",".join(f'"{name}"' for name in COLUMNS)]
    for row in rows:
        pitch = first | {"game_date": START.isoformat()} | row
        lines.append(",".join(str(pitch.get(name, "")) for name in COLUMNS))
    return b"\xef\xbb\xbf" + "\n".join(lines).encode()  # Savant starts with a byte order mark


def fake_savant(request):
    return httpx.Response(
        200, content=pitches_csv({"game_date": request.url.params["game_date_gt"]})
    )


def make_client(handler=fake_savant):
    return PoliteClient(
        transport=httpx.MockTransport(handler), sleep=lambda _: None, clock=lambda: 0.0
    )


def fetch(client, raw_dir, season=2025, **kwargs):
    return savant.fetch(client, raw_dir, season, log=lambda _: None, **kwargs)


def test_date_ranges_cover_every_day_once():
    ranges = savant.date_ranges(SEASON_START, SEASON_END)
    days = [s + timedelta(days=n) for s, e in ranges for n in range((e - s).days + 1)]
    assert days == [SEASON_START + timedelta(days=n) for n in range(195)]
    assert max((e - s).days + 1 for s, e in ranges) == savant.DAYS_PER_FILE
    assert ranges[-1][1] == SEASON_END


def test_fetch_caches_each_range_and_a_rerun_makes_no_requests(tmp_path):
    first = fetch(make_client(), tmp_path)
    files = sorted(p.name for p in (tmp_path / "savant" / "2025").iterdir())
    assert (first.downloaded, len(files)) == (39, 39)
    assert files[0] == "2025-03-18_2025-03-22.csv"
    client = make_client()
    second = fetch(client, tmp_path)
    assert (second.downloaded, second.cached, client.request_count) == (0, 39, 0)


def test_fetch_asks_for_the_regular_season_only(tmp_path):
    queries = []

    def handler(request):
        queries.append(dict(request.url.params))
        return fake_savant(request)

    fetch(make_client(handler), tmp_path)
    assert {(q["hfGT"], q["hfSea"]) for q in queries} == {("R|", "2025|")}


@pytest.mark.parametrize(
    "response", [httpx.Response(200, text="<html>Are you human?"), httpx.Response(403)]
)
def test_a_block_stops_at_once_without_retrying(response, tmp_path):
    client = make_client(lambda _: response)
    with pytest.raises(FetchError):
        fetch(client, tmp_path)
    assert client.request_count == 1
    assert list(tmp_path.rglob("*.*")) == []


def test_other_seasons_are_refused_before_any_request(tmp_path):
    client = make_client()
    with pytest.raises(FetchError, match="2024"):
        fetch(client, tmp_path, season=2024)
    assert client.request_count == 0


def test_count_pitches():
    body = pitches_csv({}, {"pitch_number": 2}, {"game_date": END.isoformat(), "game_pk": 2})
    assert savant.count_pitches(body, START, END) == 3


@pytest.mark.parametrize(
    ("rows", "problem"),
    [
        ([], "no pitches"),
        ([{}, {}], "1 repeated"),
        ([{"game_type": "S"}], "got a S pitch"),
        ([{"game_date": "2025-05-06"}], "from 2025-05-06"),
    ],
)
def test_bad_files_are_refused(rows, problem):
    with pytest.raises(FetchError, match=problem):
        savant.count_pitches(pitches_csv(*rows), START, END)


def test_a_file_at_the_row_limit_is_refused(monkeypatch):
    monkeypatch.setattr(savant, "ROW_LIMIT", 2)
    with pytest.raises(FetchError, match="split this range"):
        savant.count_pitches(pitches_csv({}, {"pitch_number": 2}), START, END)
