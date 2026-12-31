"""Tests for a season built from in-season sources only, with hand-made rows."""

import duckdb
import pytest

from saber.db import connect, create_raw_tables, transaction
from saber.ingest.in_season import LINES, prove, report, unmatched
from saber.load import BATTING_STATS, PITCHING_STATS, _pick
from saber.sources import mlb_schedule
from saber.transform import run_transforms

SEA, ATH = 136, 133
VETERAN, ROOKIE = 1, 999


@pytest.fixture
def con():
    with connect(":memory:") as connection:
        create_raw_tables(connection)
        with transaction(connection):
            mlb_schedule.load_teams(connection)
        add_person(connection, "a", VETERAN, "known001", "Vera", "Known", "knownve01")
        yield connection


def insert(con, table, **row):
    con.execute(
        f"insert into raw.{table} ({', '.join(row)}) values ({', '.join('?' * len(row))})",
        list(row.values()),
    )


def add_person(con, key, mlb_id, retro_id, first, last, bbref_id=None):
    insert(con, "chadwick_people", key_person=key, key_uuid=key, key_mlbam=mlb_id,
           key_retro=retro_id, name_first=first, name_last=last, key_bbref=bbref_id)  # fmt: skip


def add_game(con, pk, start, done=None, number=1, score=(1, 0), home=SEA, away=ATH):
    days = {"completed_date": done or start, "official_date": start, "game_pk": pk}
    insert(con, "schedule_games", **days, game_date=start, game_type="R", double_header="N",
           game_number=number, detailed_state="Final", day_night="day", venue_name="The Park",
           away_team_id=away, home_team_id=home, home_score=score[0],
           away_score=score[1])  # fmt: skip
    for team, side, name in ((home, "home", "Seattle Mariners"), (away, "away", "Athletics")):
        insert(con, "boxscore_team", **days, team_id=team, side=side, team_name=name,
               abbreviation="X", league_id=103, league_name="American League", division_id=200,
               division_name="American League West", runs=0, hits=0, left_on_base=20,
               errors=2)  # fmt: skip


def add_line(con, table, pk, player, team=SEA, name="Someone New", **values):
    stats = BATTING_STATS if table == "boxscore_batting" else PITCHING_STATS
    days = con.execute(
        "select completed_date, official_date from raw.schedule_games where game_pk = ?", [pk]
    ).fetchone()
    row = _pick(dict.fromkeys(stats, 0), stats) | {"games_played": 1} | values
    insert(con, table, completed_date=days[0], official_date=days[1], game_pk=pk, team_id=team,
           player_id=player, full_name=name, **row)  # fmt: skip


def add_retrosheet_game(con, gid="SEA202604010", day="2026-04-01"):
    insert(con, "retrosheet_gameinfo", season=2026, gid=gid, date=day, number=0,
           gametype="regular", hometeam="SEA", visteam="ATH", hruns=1, vruns=0)  # fmt: skip


def rows(con, query):
    return con.execute(query).fetchall()


def test_games_keep_mlbs_id_and_get_the_id_retrosheet_should_use(con):
    add_game(con, 1, "2026-04-01")
    add_game(con, 2, "2026-04-02", number=1)
    add_game(con, 3, "2026-04-02", number=2)
    # Still called game 2 of a doubleheader, but game 1 was postponed.
    add_game(con, 4, "2026-04-03", number=2)
    run_transforms(con)
    query = "select game_id, expected_retrosheet_id from staging.mlb_games order by 1"
    assert rows(con, query) == [
        ("mlb:1", "SEA202604010"),
        ("mlb:2", "SEA202604021"),
        ("mlb:3", "SEA202604022"),
        ("mlb:4", "SEA202604030"),
    ]


def test_a_suspended_game_counts_on_the_day_it_started(con):
    add_game(con, 1, "2026-04-01", done="2026-05-01")
    run_transforms(con)
    query = "select game_date::varchar, completed_date::varchar from analytics.fct_games"
    assert rows(con, query) == [("2026-04-01", "2026-05-01")]


def test_a_rookie_gets_a_temporary_id_and_keeps_his_name(con):
    add_person(con, "b", ROOKIE, None, "Rookie", "Jones")
    add_game(con, 1, "2026-04-01")
    add_line(con, "boxscore_batting", 1, VETERAN, name="Vera Known", plate_appearances=3)
    add_line(con, "boxscore_batting", 1, ROOKIE, name="Rookie Jones Jr.", plate_appearances=1)
    run_transforms(con)
    query = "select player_id, mlb_id, player_name, last_name from analytics.dim_players order by 1"
    assert rows(con, query) == [
        ("known001", VETERAN, "Vera Known", "Known"),
        ("mlb:999", ROOKIE, "Rookie Jones Jr.", "Jones"),
    ]
    query = "select mlb_id, player_name, step_reached, games from staging.unmatched_ids"
    assert rows(con, query) == [(ROOKIE, "Rookie Jones Jr.", "register", 1)]
    assert unmatched(con) == (1, 0.25)


def test_a_player_from_an_earlier_season_keeps_lahmans_facts(con):
    insert(con, "lahman_people", ID=1, playerID="knownve01", bbrefID="knownve01",
           retroID="known001", nameFirst="Vera", nameLast="Known", bats="L")  # fmt: skip
    add_game(con, 1, "2026-04-01")
    add_line(con, "boxscore_batting", 1, VETERAN, name="V. Known")
    run_transforms(con)
    query = "select player_id, lahman_player_id, player_name, bats from analytics.dim_players"
    assert rows(con, query) == [("known001", "knownve01", "Vera Known", "L")]


def test_a_pitcher_who_never_batted_has_a_batting_line_of_zeros(con):
    add_game(con, 1, "2026-04-01")
    add_line(con, "boxscore_pitching", 1, VETERAN, outs=3)
    run_transforms(con)
    query = "select player_id, team_id, plate_appearances, hits from analytics.fct_batting_game"
    assert rows(con, query) == [("known001", "SEA", 0, 0)]


def test_an_announced_pitcher_who_never_played_is_left_out(con):
    """MLB lists him with no games played. One who only faced no batter did play, so he stays."""
    add_game(con, 1, "2026-04-01")
    add_line(con, "boxscore_pitching", 1, VETERAN, batters_faced=0, outs=1)
    add_line(con, "boxscore_pitching", 1, ROOKIE, batters_faced=0, games_played=0)
    add_line(con, "boxscore_batting", 1, ROOKIE, games_played=0)
    run_transforms(con)
    assert rows(con, "select player_id from analytics.fct_pitching_game") == [("known001",)]
    assert rows(con, "select player_id from analytics.fct_batting_game") == [("known001",)]


def test_teams_and_records_come_from_box_scores(con):
    add_game(con, 1, "2026-04-01", score=(5, 2))
    run_transforms(con)
    query = (
        "select season, team_id, team_name, league, division from analytics.dim_teams order by 2"
    )
    assert rows(con, query) == [
        (2026, "ATH", "Athletics", "AL", "West"),
        (2026, "SEA", "Seattle Mariners", "AL", "West"),
    ]
    # Left on base stays empty: MLB's team figure is about twice the real one.
    query = """select team_id, is_home, wins, losses, errors, left_on_base
        from analytics.fct_team_game order by 1"""
    assert rows(con, query) == [("ATH", False, 0, 1, 2, None), ("SEA", True, 1, 0, 2, None)]


def test_the_season_is_labeled_mlb_until_retrosheet_has_it(con):
    add_game(con, 1, "2026-04-01")
    add_line(con, "boxscore_batting", 1, ROOKIE, hits=2, at_bats=4)
    run_transforms(con)
    source = "select season_totals_source, retrosheet_teams from analytics.season_sources"
    assert rows(con, source) == [("mlb", 0)]
    totals = "select player_id, source, hits from analytics.fct_batting_season_totals"
    assert rows(con, totals) == [("mlb:999", "mlb", 2)]

    # Retrosheet publishes: its rows replace every MLB row for the season, never mixing the two.
    add_retrosheet_game(con)
    insert(con, "retrosheet_teamstats", season=2026, gid="SEA202604010", team="SEA",
           stattype="value", gametype="regular", date="2026-04-01", vishome="h")  # fmt: skip
    insert(con, "retrosheet_batting", season=2026, gid="SEA202604010", id="rook001", team="SEA",
           stattype="value", gametype="regular", date="2026-04-01", b_h=1)  # fmt: skip
    run_transforms(con)
    assert rows(con, "select game_id from analytics.fct_games") == [("SEA202604010",)]
    assert rows(con, source) == [("retrosheet", 1)]
    assert rows(con, totals) == [("rook001", "retrosheet", 1)]
    assert unmatched(con) == (0, 0)


@pytest.fixture
def truth_path(tmp_path):
    """Retrosheet's version of one game, and a register that now knows the rookie."""
    path = tmp_path / "truth.duckdb"
    with connect(path) as truth:
        create_raw_tables(truth)
        add_person(truth, "a", VETERAN, "known001", "Vera", "Known")
        add_person(truth, "b", ROOKIE, "rook001", "Rookie", "Jones")
        add_retrosheet_game(truth)
        for player, hits in (("known001", 1), ("rook001", 2)):
            insert(truth, "retrosheet_batting", season=2026, gid="SEA202604010", id=player,
                   team="SEA", opp="ATH", stattype="value", gametype="regular",
                   date="2026-04-01", vishome="h", b_h=hits)  # fmt: skip
        run_transforms(truth)
    return path


def test_prove_resolves_temporary_ids_and_finds_a_changed_stat(con, truth_path):
    add_game(con, 1, "2026-04-01")
    add_line(con, "boxscore_batting", 1, VETERAN, hits=1)
    add_line(con, "boxscore_batting", 1, ROOKIE, hits=3)  # Retrosheet has 2
    run_transforms(con)
    proof = prove(con, truth_path)
    assert proof.lines["fct_batting_game"] == (2, 0, 0)
    assert proof.lines["fct_games"] == (1, 0, 0)
    assert (proof.temporary_ids, proof.unresolved_ids, proof.unnamed) == (1, 0, 0)
    hits = [d for d in proof.differences if (d.table, d.column) == ("fct_batting_game", "hits")]
    assert [(d.lines, d.ours, d.retrosheet) for d in hits] == [(1, 4, 3)]
    assert "Someone" not in report(proof)  # never a player's name or line
    with pytest.raises(duckdb.Error):  # detached again
        con.execute("select * from truth.staging.retrosheet_games")


def test_prove_counts_lines_on_one_side_only(con, truth_path):
    add_game(con, 1, "2026-04-01")
    add_game(con, 2, "2026-04-02")
    add_line(con, "boxscore_batting", 1, VETERAN)
    add_line(con, "boxscore_batting", 2, VETERAN)
    run_transforms(con)
    assert prove(con, truth_path).lines["fct_batting_game"] == (1, 1, 1)


def test_the_proof_covers_every_table_an_in_season_source_fills():
    assert set(LINES) == {"fct_games", "fct_team_game", "fct_batting_game", "fct_pitching_game"}
