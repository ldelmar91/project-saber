"""Tests for `saber verify`, using tiny hand-made schedule and boxscore files."""

import json
from datetime import date

import pytest

from saber.cli import main
from saber.ingest.verify import verify

DAY = date(2025, 4, 1)


def make_schedule():
    teams = {
        "away": {"team": {"id": 1}, "score": 3},
        "home": {"team": {"id": 2}, "score": 2},
    }
    status = {"codedGameState": "F"}
    g = {"gamePk": 9, "officialDate": "2025-04-01", "status": status, "teams": teams}
    return {"dates": [{"date": "2025-04-01", "games": [g]}]}


def make_side(team_id, runs, hits, wins, losses):
    return {
        "team": {"id": team_id},
        "teamStats": {"batting": {"runs": runs, "hits": hits}},
        "players": {
            "ID1": {"stats": {"batting": {"runs": runs, "hits": hits}, "pitching": {}}},
            "ID2": {"stats": {"batting": {}, "pitching": {"wins": wins, "losses": losses}}},
            "ID3": {"stats": {"batting": {}, "pitching": {}}},  # on the bench
        },
    }


def make_boxscore():
    return {"teams": {"away": make_side(1, 3, 7, 1, 0), "home": make_side(2, 2, 5, 0, 1)}}


def write(raw_dir, schedule=None, boxscore=None):
    for kind, name, body in (("schedule", DAY, schedule), ("boxscore", 9, boxscore)):
        if body is not None:
            (raw_dir / kind).mkdir(parents=True, exist_ok=True)
            (raw_dir / kind / f"{name}.json").write_text(json.dumps(body))


def test_good_files_have_no_problems(tmp_path):
    write(tmp_path, make_schedule(), make_boxscore())
    result = verify(tmp_path, DAY, DAY, expected_games=1)
    assert (result.days, result.games, result.problems) == (1, 1, [])


def test_missing_files_are_reported(tmp_path):
    assert "schedule missing" in verify(tmp_path, DAY, DAY).problems[0]
    write(tmp_path, make_schedule())
    assert "boxscore missing" in verify(tmp_path, DAY, DAY).problems[0]


def test_wrong_game_count_is_reported(tmp_path):
    write(tmp_path, make_schedule(), make_boxscore())
    problems = verify(tmp_path, DAY, DAY, expected_games=2).problems
    assert problems == ["expected 2 final games, found 1"]


def _set_team_runs(box):
    box["teams"]["away"]["teamStats"]["batting"]["runs"] = 4


def _set_player_hits(box):
    box["teams"]["home"]["players"]["ID1"]["stats"]["batting"]["hits"] = 1


def _drop_win(box):
    box["teams"]["away"]["players"]["ID2"]["stats"]["pitching"]["wins"] = 0


def _swap_team(box):
    box["teams"]["home"]["team"]["id"] = 99


def _break_structure(box):
    del box["teams"]["home"]


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        (_set_team_runs, "away runs: boxscore 4, schedule 3"),
        (_set_player_hits, "home hits: players sum to 1, team total 5"),
        (_drop_win, "away pitching wins: 0, expected 1"),
        (_swap_team, "home team differs"),
        (_break_structure, "unexpected file structure"),
    ],
)
def test_inconsistent_boxscore_is_reported(tmp_path, damage, message):
    boxscore = make_boxscore()
    damage(boxscore)
    write(tmp_path, make_schedule(), boxscore)
    assert any(message in p for p in verify(tmp_path, DAY, DAY).problems)


def test_cli_verify_exit_codes(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    args = ["verify", "--start", "2025-04-01", "--end", "2025-04-01"]
    assert main(args) == 1
    write(tmp_path / "raw", make_schedule(), make_boxscore())
    assert main(args) == 0
    assert "0 problems" in capsys.readouterr().out
