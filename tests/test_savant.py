"""Tests for fetching Savant pitches. Every response is hand-made; nothing touches the network."""

from datetime import date, timedelta

import duckdb
import httpx
import pytest
from test_transform import add_person, insert

from saber.config import SEASON_END, SEASON_START
from saber.db import connect, create_raw_tables
from saber.download import FetchError, PoliteClient
from saber.raw_load import LoadError, table_columns
from saber.sources import savant
from saber.transform import run_transforms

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


PITCH = {"season": 2025, "game_pk": 1, "at_bat_number": 1, "pitch_number": 1, "inning": 1}
PITCH |= {"game_date": "2025-05-01", "batter": 12, "pitcher": 34, "inning_topbot": "Bot"}
PITCH |= {"type": "X", "description": "hit_into_play"}


@pytest.fixture
def con():
    """A warehouse with one matched game, MIA at ATL, and one known player, MLB ID 12."""
    with connect(":memory:") as connection:
        create_raw_tables(connection)
        team = {"season": 2025, "lgID": "NL", "name": "Test Team"}
        for code, franchise, mlb_id in (("ATL", "ATL", 144), ("MIA", "FLA", 146)):
            ids = {"teamID": code, "teamIDretro": code, "franchID": franchise}
            insert(connection, "lahman_teams", team | ids)
            insert(connection, "mlb_teams", {"franchise_id": franchise, "mlb_team_id": mlb_id})
        game = {"season": 2025, "gid": "ATL202505010", "date": "2025-05-01", "number": 0}
        game |= {"gametype": "regular", "hometeam": "ATL", "visteam": "MIA"}
        insert(connection, "retrosheet_gameinfo", game | {"hruns": 5, "vruns": 2})
        game = {"season": 2025, "game_pk": 1, "official_date": "2025-05-01", "game_number": 1}
        game |= {"home_team_id": 144, "away_team_id": 146, "home_score": 5, "away_score": 2}
        insert(connection, "mlb_schedule_games", game)
        add_person(connection, "testa01", "testa001")
        person = {"key_person": "a", "key_uuid": "a", "key_retro": "testa001", "key_mlbam": 12}
        insert(connection, "chadwick_people", person)
        line = {"season": 2025, "playerID": "testa01", "stint": 1, "teamID": "ATL", "lgID": "NL"}
        insert(connection, "lahman_batting", line)
        yield connection


def test_pitches_use_the_shared_game_player_and_team_ids(con):
    insert(con, "savant_pitches", PITCH, PITCH | {"pitch_number": 2, "inning_topbot": "Top"})
    run_transforms(con)
    query = """
        select game_id, batter_id, pitcher_id, batting_team_id, fielding_team_id
        from analytics.fct_pitches order by pitch_number
    """
    assert con.execute(query).fetchall() == [
        ("ATL202505010", "testa001", None, "ATL", "MIA"),  # pitcher 34 is in no other source
        ("ATL202505010", "testa001", None, "MIA", "ATL"),
    ]


def test_exit_velocity_counts_tracked_balls_in_play_only(con):
    foul = {"type": "S", "description": "foul"}
    rows = [{"launch_speed": 95}, {"launch_speed": 94.9}, {}, foul | {"launch_speed": 70}]
    for number, row in enumerate(rows):
        insert(con, "savant_pitches", PITCH | {"pitch_number": number} | row)
    run_transforms(con)
    query = "select exit_velocity, is_hard_hit from analytics.fct_pitches order by pitch_number"
    assert con.execute(query).fetchall() == [(95, 1), (94.9, 0), (None, None), (None, None)]


def test_coverage_reports_unmatched_games_and_players(con):
    insert(con, "savant_pitches", PITCH, PITCH | {"pitch_number": 2}, PITCH | {"game_pk": 2})
    run_transforms(con)
    query = "select * from analytics.source_coverage where source = 'savant'"
    assert con.execute(query).fetchall() == [(2025, "savant", 4, 2, 1, 2, None, None, 1)]


def raw_csv(*rows):
    """A CSV with every column raw.savant_pitches loads."""
    with connect(":memory:") as con:
        create_raw_tables(con)
        ours = {"season", *savant.COMPUTED}
        names = ["des", *(n for n in table_columns(con, "savant_pitches") if n not in ours)]
    lines = [",".join(names), *(",".join(str(row.get(n, "")) for n in names) for row in rows)]
    return b"\xef\xbb\xbf" + "\n".join(lines).encode()


def test_fetch_uses_the_dates_of_the_season_asked_for(tmp_path):
    fetch(make_client(), tmp_path, season=2026)
    files = sorted(path.name for path in (tmp_path / "savant" / "2026").iterdir())
    assert (files[0], files[-1]) == ("2026-03-25_2026-03-29.csv", "2026-09-26_2026-09-27.csv")


def write_range(raw_dir, start, end, *rows):
    path = savant.range_file(raw_dir, 2026, date(2026, *start), date(2026, *end))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw_csv(*(PITCH | row for row in rows)))


def test_load_games_takes_finished_games_only_and_replaces_them(con, tmp_path):
    opening = {"game_date": "2026-03-25"}
    write_range(
        tmp_path, (3, 25), (3, 29), opening, opening | {"game_pk": 2}, opening | {"game_pk": 3}
    )
    first, last = {1: date(2026, 3, 25)}, {2: date(2026, 3, 25), 9: date(2026, 3, 26)}

    def loaded():
        query = "select game_pk, pitch_number from raw.savant_pitches order by all"
        return con.execute(query).fetchall()

    insert(con, "savant_pitches", PITCH | {"game_pk": 50})  # another season stays
    assert savant.load_games(con, tmp_path, 2026, first) == []
    # Game 3 is in the file but isn't finished, and game 9 has no pitches yet.
    assert savant.load_games(con, tmp_path, 2026, last) == [9]
    assert loaded() == [(1, 1), (2, 1), (50, 1)]
    # A corrected file replaces only the game asked for.
    write_range(tmp_path, (3, 25), (3, 29), opening | {"pitch_number": 7})
    for _ in range(2):
        assert savant.load_games(con, tmp_path, 2026, first) == []
        assert loaded() == [(1, 7), (2, 1), (50, 1)]


def test_load_games_without_a_cached_file_loads_nothing(con, tmp_path):
    assert savant.load_games(con, tmp_path, 2026, {5: date(2026, 4, 1)}) == [5]


def write_season(raw_dir):
    for start, end in savant.date_ranges(SEASON_START, SEASON_END):
        path = savant.range_file(raw_dir, 2025, start, end)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw_csv(PITCH | {"game_pk": start.toordinal(), "game_date": start}))


def test_load_twice_gives_the_same_rows(con, tmp_path):
    write_season(tmp_path)
    for _ in range(2):
        assert savant.load(con, tmp_path, 2025) == {"savant_pitches": 39}
    assert con.execute("select count(launch_speed) from raw.savant_pitches").fetchone() == (0,)


def test_load_refuses_missing_cut_off_or_repeated_files(con, tmp_path, monkeypatch):
    write_season(tmp_path)
    savant.load(con, tmp_path, 2025)
    path = savant.range_file(tmp_path, 2025, date(2025, 3, 18), date(2025, 3, 22))
    path.write_bytes(raw_csv(PITCH, PITCH))
    with pytest.raises(duckdb.ConstraintException):
        savant.load(con, tmp_path, 2025)
    monkeypatch.setattr(savant, "ROW_LIMIT", 2)
    with pytest.raises(LoadError, match="row limit"):
        savant.load(con, tmp_path, 2025)
    path.unlink()
    with pytest.raises(LoadError, match="missing 1 files, starting with 2025-03-18"):
        savant.load(con, tmp_path, 2025)
    assert con.execute("select count(*) from raw.savant_pitches").fetchone() == (39,)


def add_plays(con, *plays):
    play = {"season": 2025, "gid": "ATL202505010", "date": "2025-05-01", "gametype": "regular"}
    play |= {"event": "S7", "inning": 1, "top_bot": 1, "batteam": "ATL", "pitteam": "MIA"}
    play |= {"batter": "testa001", "pitcher": "testp001", "pa": 1, "bunt": 0}
    insert(con, "retrosheet_plays", *(play | row for row in plays))


def test_the_last_pitch_of_a_plate_appearance_links_to_its_play(con):
    """Savant's numbers have gaps at truncated_pa, and Retrosheet's at plays such as steals."""
    single = {"events": "single"}
    insert(con, "savant_pitches", PITCH | {"type": "B", "description": "ball"})
    insert(con, "savant_pitches", PITCH | {"pitch_number": 2} | single)
    insert(con, "savant_pitches", PITCH | {"at_bat_number": 2, "events": "truncated_pa"})
    insert(con, "savant_pitches", PITCH | {"at_bat_number": 3} | single)
    add_plays(con, {"pn": 1}, {"pn": 2, "pa": 0}, {"pn": 4, "bunt": 1})
    run_transforms(con)
    query = """
        select at_bat_number, pitch_number, play_number, is_bunt
        from analytics.fct_pitches order by 1, 2
    """
    assert con.execute(query).fetchall() == [
        (1, 1, None, None),
        (1, 2, 1, False),
        (2, 1, None, None),
        (3, 1, 4, True),
    ]


def test_a_game_with_different_plate_appearance_counts_is_not_linked(con):
    insert(con, "savant_pitches", PITCH | {"events": "single"})
    add_plays(con, {"pn": 1}, {"pn": 2})
    run_transforms(con)
    assert con.execute("select play_number from analytics.fct_pitches").fetchall() == [(None,)]


def test_expected_woba_leaves_out_catchers_interference(con):
    results = [
        {"events": "single", "estimated_woba_using_speedangle": 0.5, "woba_denom": 1},
        {"events": "catcher_interf", "woba_denom": 1},
        {"events": "intent_walk"},
    ]
    for number, row in enumerate(results):
        insert(con, "savant_pitches", PITCH | {"at_bat_number": number} | row)
    run_transforms(con)
    query = """
        select sum(expected_woba_value), sum(expected_woba_denominator), sum(woba_denominator)
        from analytics.fct_pitches
    """
    assert con.execute(query).fetchone() == (0.5, 1, 2)
