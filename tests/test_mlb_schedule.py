"""Tests for loading the cached MLB schedule and matching its games to Retrosheet's."""

import json

import pytest

from saber import cli
from saber.config import SEASON, get_settings
from saber.db import connect, create_raw_tables
from saber.raw_load import LoadError
from saber.sources import mlb_schedule
from saber.transform import run_transforms, unmatched_games

BRAVES, MARLINS = 144, 146  # MLB's team IDs, from reference/mlb_teams.csv


@pytest.fixture
def con():
    with connect(":memory:") as connection:
        create_raw_tables(connection)
        for code, franchise in (("ATL", "ATL"), ("MIA", "FLA")):
            connection.execute(
                "insert into raw.lahman_teams (season, teamID, teamIDretro, franchID, lgID, name) "
                "values (2025, ?, ?, ?, 'NL', 'Test Team')",
                [code, code, franchise],
            )
        yield connection


def mlb_game(pk, day="2025-05-01", number=1, home=5, away=2, state="F"):
    return {
        "gamePk": pk,
        "officialDate": day,
        "gameNumber": number,
        "status": {"codedGameState": state},
        "teams": {
            "home": {"team": {"id": BRAVES}, "score": home},
            "away": {"team": {"id": MARLINS}, "score": away},
        },
    }


def cache(raw_dir, day, *games):
    path = raw_dir / "schedule" / f"{day}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"dates": [{"date": day, "games": list(games)}]}))


def add_retrosheet(con, *numbers, day="2025-05-01", home=5, away=2):
    for number in numbers:
        con.execute(
            "insert into raw.retrosheet_gameinfo "
            "(season, gid, date, number, gametype, hometeam, visteam, hruns, vruns) "
            "values (2025, ?, ?, ?, 'regular', 'ATL', 'MIA', ?, ?)",
            [f"ATL{day.replace('-', '')}{number}", day, number, home, away],
        )


def crosswalk(con):
    query = "select game_id, game_pk from staging.game_crosswalk order by game_id"
    return con.execute(query).fetchall()


def test_load_twice_gives_the_same_rows_and_keeps_other_seasons(con, tmp_path):
    cache(tmp_path, "2025-05-01", mlb_game(1), mlb_game(9, state="D"))  # 9 was postponed
    cache(tmp_path, "2024-05-01", mlb_game(3, day="2024-05-01"))
    mlb_schedule.load(con, tmp_path, 2024)
    for _ in range(2):
        assert mlb_schedule.load(con, tmp_path, 2025) == {"mlb_teams": 30, "mlb_schedule_games": 1}
    query = "select season, game_pk from raw.mlb_schedule_games order by 1"
    assert con.execute(query).fetchall() == [(2024, 3), (2025, 1)]


def test_a_suspended_game_listed_twice_counts_once_on_the_day_it_started(con, tmp_path):
    cache(tmp_path, "2025-05-01", mlb_game(1))
    cache(tmp_path, "2025-05-02", mlb_game(1))  # resumed: officialDate is still May 1
    mlb_schedule.load(con, tmp_path, 2025)
    query = "select official_date::varchar from raw.mlb_schedule_games"
    assert con.execute(query).fetchall() == [("2025-05-01",)]


def test_a_bad_or_missing_file_changes_nothing(con, tmp_path):
    with pytest.raises(LoadError, match="no 2025 files"):
        mlb_schedule.load(con, tmp_path, 2025)
    cache(tmp_path, "2025-05-01", mlb_game(1))
    mlb_schedule.load(con, tmp_path, 2025)
    cache(tmp_path, "2025-05-02", {"gamePk": 2})
    with pytest.raises(LoadError, match="2025-05-02.json"):
        mlb_schedule.load(con, tmp_path, 2025)
    assert con.execute("select count(*) from raw.mlb_schedule_games").fetchone() == (1,)


def test_doubleheaders_match_on_game_number_even_with_equal_scores(con, tmp_path):
    """MLB's IDs needn't be in playing order, so game 2 has the lower one here."""
    cache(tmp_path, "2025-05-01", mlb_game(20, number=1), mlb_game(10, number=2))
    cache(tmp_path, "2025-05-02", mlb_game(30, day="2025-05-02"))
    mlb_schedule.load(con, tmp_path, 2025)
    add_retrosheet(con, 1, 2)
    add_retrosheet(con, 0, day="2025-05-02")  # Retrosheet numbers a single game 0
    run_transforms(con)
    assert crosswalk(con) == [("ATL202505011", 20), ("ATL202505012", 10), ("ATL202505020", 30)]
    assert unmatched_games(con) == []


def test_problem_games_stay_out_of_the_crosswalk_and_are_reported(con, tmp_path):
    cache(tmp_path, "2025-05-01", mlb_game(1, home=6))  # Retrosheet says 5
    cache(tmp_path, "2025-05-02", mlb_game(2, day="2025-05-02"))  # not in Retrosheet
    cache(tmp_path, "2025-05-03", *(mlb_game(pk, day="2025-05-03") for pk in (3, 4)))
    mlb_schedule.load(con, tmp_path, 2025)
    add_retrosheet(con, 0)
    add_retrosheet(con, 0, day="2025-05-03")
    add_retrosheet(con, 0, day="2025-05-04")  # not in the schedule
    run_transforms(con)
    assert crosswalk(con) == []
    assert unmatched_games(con) == [
        (2025, "away team or score differs", 1),
        (2025, "not in MLB schedule", 1),
        (2025, "not in Retrosheet", 1),
        (2025, "several candidates", 2),
    ]


def test_cli_load_warns_about_unmatched_games(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SABER_DB_PATH", str(tmp_path / "saber.duckdb"))
    cache(tmp_path / "raw", "2025-05-01", mlb_game(1))
    assert cli.main(["load", "--source", "mlb_schedule"]) == 0
    assert "warning: 2025 games left out of the crosswalk: 1" in capsys.readouterr().out


def test_cli_loading_everything_carries_on_without_a_schedule(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SABER_DB_PATH", str(tmp_path / "saber.duckdb"))
    monkeypatch.setattr(cli, "LOADERS", {"mlb_schedule": mlb_schedule.load})
    assert cli.main(["load"]) == 0
    out = capsys.readouterr().out
    assert "warning: no cached MLB schedule" in out
    assert "built   staging.game_crosswalk  0 rows" in out


@pytest.mark.data
def test_every_game_matches_exactly_one_mlb_game():
    db_path = get_settings().db_path
    if not db_path.exists():
        pytest.skip(f"{db_path} does not exist; run `uv run saber load` first")
    with connect(db_path, read_only=True) as con:
        assert unmatched_games(con) == []
        query = """
            select count(*), count(distinct x.game_id), count(distinct x.game_pk)
            from analytics.fct_games as g
            left join staging.game_crosswalk as x using (game_id)
            where g.season = ?
        """
        games, game_ids, game_pks = con.execute(query, [SEASON]).fetchone()
        assert games == game_ids == game_pks
        # Both games of the Aug 9 Braves doubleheader: game 2 has the lower MLB ID.
        query = "select game_pk from staging.game_crosswalk where game_id like 'ATL20250809%'"
        assert con.execute(f"{query} order by game_id").fetchall() == [(778431,), (776819,)]
