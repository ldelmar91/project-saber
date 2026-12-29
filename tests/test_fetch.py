"""Tests for `saber fetch`. Every response is hand-made; nothing here touches the network."""

import io
import zipfile

import httpx
import pytest
from test_fangraphs import fake_fangraphs
from test_savant import fake_savant
from test_savant_fielding import fake_savant_fielding

from saber import cli
from saber.download import MAX_ATTEMPTS, FetchError, PoliteClient, fetch_files
from saber.sources import chadwick, retrosheet

PEOPLE_CSV = b"key_person,key_uuid,key_mlbam,key_retro,key_bbref,key_fangraphs\nab,cd,1,x,y,2\n"


def season_zip_bytes(season=2025, tables=retrosheet.TABLES):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for table in tables:
            archive.writestr(f"{season}{table}.csv", "gid\n")
    return buffer.getvalue()


def fake_sources(request):
    if request.url.host == "www.retrosheet.org":
        return httpx.Response(200, content=season_zip_bytes())
    if request.url.host == "www.fangraphs.com":
        return fake_fangraphs(request)
    if request.url.path.startswith("/leaderboard/"):
        return fake_savant_fielding(request)
    if request.url.host == "baseballsavant.mlb.com":
        return fake_savant(request)
    return httpx.Response(200, content=PEOPLE_CSV)


def make_client(handler=fake_sources):
    return PoliteClient(
        transport=httpx.MockTransport(handler), sleep=lambda _: None, clock=lambda: 0.0
    )


def all_files(raw_dir):
    return [retrosheet.season_zip(raw_dir, 2025), *chadwick.people_files(raw_dir)]


def fetch(client, files, **kwargs):
    return fetch_files(client, files, log=lambda _: None, **kwargs)


def test_fetch_writes_the_cache_layout_and_rerun_makes_no_requests(tmp_path):
    first = fetch(make_client(), all_files(tmp_path))
    assert (first.downloaded, first.cached) == (17, 0)
    files = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()}
    assert files == {"retrosheet/2025/2025csvs.zip"} | {
        f"chadwick/people-{c}.csv" for c in "0123456789abcdef"
    }

    client = make_client()
    second = fetch(client, all_files(tmp_path))
    assert (second.downloaded, second.cached, client.request_count) == (0, 17, 0)


def test_refresh_replaces_cached_files(tmp_path):
    file = chadwick.people_files(tmp_path)[0]
    file.path.parent.mkdir(parents=True)
    file.path.write_bytes(b"old")
    assert fetch(make_client(), [file], refresh=True).downloaded == 1
    assert file.path.read_bytes() == PEOPLE_CSV


def test_failed_refresh_keeps_the_old_file(tmp_path):
    file = retrosheet.season_zip(tmp_path, 2025)
    file.path.parent.mkdir(parents=True)
    file.path.write_bytes(b"old")
    client = make_client(lambda _: httpx.Response(200, text="<html>"))
    with pytest.raises(FetchError, match="not a valid zip"):
        fetch(client, [file], refresh=True)
    assert client.request_count == MAX_ATTEMPTS
    assert file.path.read_bytes() == b"old"


def test_zip_check():
    assert retrosheet.check_zip(season_zip_bytes(), 2025) is None
    without_plays = season_zip_bytes(tables=retrosheet.TABLES[:-1])
    assert retrosheet.check_zip(without_plays, 2025) == "zip is missing 2025plays.csv"
    damaged = season_zip_bytes().replace(b"gid\n", b"xxx\n", 1)
    assert "damaged" in retrosheet.check_zip(damaged, 2025)


def test_people_csv_check():
    assert chadwick.check_people_csv(PEOPLE_CSV) is None
    assert chadwick.check_people_csv(b"\xef\xbb\xbf" + PEOPLE_CSV) is None
    assert "key_retro" in chadwick.check_people_csv(PEOPLE_CSV.replace(b"key_retro", b"other"))
    assert chadwick.check_people_csv(b"") is not None


@pytest.mark.parametrize(("handler", "code"), [(fake_sources, 0), (None, 1)])
def test_cli_fetch(handler, code, monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    missing = handler or (lambda _: httpx.Response(404))
    monkeypatch.setattr(cli, "PoliteClient", lambda: make_client(missing))
    assert cli.main(["fetch", "--season", "2025"]) == code
    output = capsys.readouterr()
    assert ("256 files downloaded" in output.out) if code == 0 else ("404" in output.err)
