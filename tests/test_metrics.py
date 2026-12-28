"""Tests for the Tier 1 metrics in sql/metrics/, using tiny hand-made analytics rows."""

from datetime import date

import pytest

from saber import metrics
from saber.config import SQL_DIR
from saber.db import connect, create_raw_tables
from saber.transform import run_transforms


@pytest.fixture
def con():
    """Empty analytics tables with their real columns, built from empty raw tables."""
    with connect(":memory:") as connection:
        create_raw_tables(connection)
        run_transforms(connection)
        insert(
            connection,
            "dim_players",
            {"player_id": "batta001", "player_name": "Ann Batter"},
            {"player_id": "pitcp001", "player_name": "Pat Pitcher"},
        )
        yield connection


def insert(con, table, *rows):
    for row in rows:
        names = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        con.execute(f"insert into analytics.{table} ({names}) values ({marks})", list(row.values()))


def build_season_sources(con):
    """Rebuild the per-season source flag from the rows a test inserted."""
    con.execute((SQL_DIR / "analytics" / "16_season_sources.sql").read_text(encoding="utf-8"))


def source_of(con, season):
    build_season_sources(con)
    query = "select season_totals_source from analytics.season_sources where season = ?"
    return con.execute(query, [season]).fetchone()[0]


def add_team(
    con, season, team_id, name, league="AL", division="East", *, lahman=True, lahman_games=162
):
    insert(
        con,
        "dim_teams",
        {"season": season, "team_id": team_id, "team_name": name, "league": league}
        | {"division": division},
    )
    if lahman:
        insert(
            con,
            "fct_team_season",
            {"season": season, "team_id": team_id, "games": lahman_games},
        )


def add_game(con, game_id, game_date, home, away, home_won, game_number=0):
    """A game, and both teams' lines in it."""
    insert(
        con,
        "fct_games",
        {"season": game_date.year, "game_id": game_id, "game_date": game_date}
        | {"game_number": game_number, "home_team_id": home, "away_team_id": away},
    )
    for team, won in ((home, home_won), (away, not home_won)):
        insert(
            con,
            "fct_team_game",
            {"season": game_date.year, "game_id": game_id, "team_id": team}
            | {"game_date": game_date, "wins": int(won), "losses": int(not won), "ties": 0},
        )


BATTING = {"plate_appearances": 5, "at_bats": 4, "hits": 2, "doubles": 1, "triples": 0}
BATTING |= {"home_runs": 1, "walks": 1, "hit_by_pitch": 0, "sacrifice_flies": 0}
PITCHING = {"games_started": 1, "wins": 1, "losses": 0, "saves": 0, "outs_pitched": 18}
PITCHING |= {"hits_allowed": 5, "earned_runs": 2, "walks_allowed": 1, "pitcher_strikeouts": 7}


def lahman_batting(con, season, team_id, stint, **counts):
    row = {"season": season, "player_id": "batta001", "team_id": team_id, "stint": stint}
    insert(con, "fct_batting_season", row | {"games": 1} | BATTING | counts)


def game_batting(con, game_id, game_date, team_id, **counts):
    row = {"season": game_date.year, "game_id": game_id, "team_id": team_id}
    row |= {"player_id": "batta001", "game_date": game_date}
    insert(con, "fct_batting_game", row | BATTING | counts)


def one(rows, **match):
    found = [row for row in rows if all(row[key] == value for key, value in match.items())]
    assert len(found) == 1, found
    return found[0]


def test_unknown_metric_is_an_error(con):
    with pytest.raises(ValueError, match="expected one metric file"):
        metrics.run_metric(con, "no_such_metric", {})


def test_traded_batter_rolls_up_across_stints_in_stint_order(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas", league="NL")
    lahman_batting(con, 2025, "BBB", 1, at_bats=10, hits=5)  # .500
    lahman_batting(con, 2025, "AAA", 2, at_bats=30, hits=6)  # .200

    build_season_sources(con)
    [line] = metrics.batting_season_lines(con, 2025, 2025)
    assert line["teams"] == "Betas, Alphas"
    assert line["games"] == 2
    assert line["at_bats"] == 40
    assert line["batting_average"] == 0.275  # 11 / 40, not the average of .500 and .200
    assert line["source"] == "lahman"

    by_team = metrics.batting_season_lines(con, 2025, 2025, by_team=True)
    assert one(by_team, team_id="AAA")["batting_average"] == 0.2
    assert one(by_team, team_id="BBB")["batting_average"] == 0.5


def test_batting_rates_follow_the_definitions(con):
    add_team(con, 2025, "AAA", "Alphas")
    lahman_batting(
        con,
        2025,
        "AAA",
        1,
        at_bats=10,
        hits=4,
        doubles=1,
        triples=1,
        home_runs=1,
        walks=2,
        hit_by_pitch=1,
        sacrifice_flies=1,
    )
    build_season_sources(con)
    [line] = metrics.batting_season_lines(con, 2025, 2025)
    assert line["on_base_percentage"] == round(7 / 14, 3)
    assert line["slugging_percentage"] == round(10 / 10, 3)  # TB = 4 + 1 + 2 + 3
    assert line["on_base_plus_slugging"] == round(7 / 14 + 1, 3)


def test_rates_with_a_zero_denominator_are_null_not_zero(con):
    add_team(con, 2025, "AAA", "Alphas")
    lahman_batting(con, 2025, "AAA", 1, plate_appearances=0, at_bats=0, hits=0, walks=0)
    build_season_sources(con)
    [line] = metrics.batting_season_lines(con, 2025, 2025)
    assert line["batting_average"] is None
    assert line["on_base_plus_slugging"] is None


def test_season_without_lahman_falls_back_to_retrosheet_game_lines(con):
    add_team(con, 2026, "AAA", "Alphas", lahman=False)
    add_team(con, 2026, "BBB", "Betas", lahman=False)
    add_game(con, "AAA202604010", date(2026, 4, 1), "AAA", "BBB", home_won=True)
    add_game(con, "AAA202604020", date(2026, 4, 2), "AAA", "BBB", home_won=True)
    game_batting(con, "AAA202604010", date(2026, 4, 1), "AAA", at_bats=4, hits=2)
    # A game with no plate appearance still counts as a game played
    game_batting(
        con,
        "AAA202604020",
        date(2026, 4, 2),
        "AAA",
        plate_appearances=0,
        at_bats=0,
        hits=0,
        doubles=0,
        home_runs=0,
        walks=0,
    )

    build_season_sources(con)
    [line] = metrics.batting_season_lines(con, 2026, 2026)
    assert line["source"] == "retrosheet"
    assert line["games"] == 2
    assert line["batting_average"] == 0.5
    assert line["teams"] == "Alphas"


def test_season_lahman_only_partly_covers_uses_retrosheet_for_everyone(con):
    add_team(con, 2026, "AAA", "Alphas")  # Lahman has one team
    add_team(con, 2026, "BBB", "Betas", lahman=False)  # Retrosheet has both
    add_game(con, "AAA202604010", date(2026, 4, 1), "AAA", "BBB", home_won=True)
    lahman_batting(con, 2026, "AAA", 1, at_bats=99)
    game_batting(con, "AAA202604010", date(2026, 4, 1), "AAA")

    build_season_sources(con)
    [line] = metrics.batting_season_lines(con, 2026, 2026)
    assert (line["source"], line["at_bats"]) == ("retrosheet", 4)


def test_each_season_picks_its_own_source(con):
    add_team(con, 2025, "AAA", "Alphas")
    lahman_batting(con, 2025, "AAA", 1)
    add_team(con, 2026, "AAA", "Alphas", lahman=False)
    add_team(con, 2026, "BBB", "Betas", lahman=False)
    add_game(con, "AAA202604010", date(2026, 4, 1), "AAA", "BBB", home_won=True)
    game_batting(con, "AAA202604010", date(2026, 4, 1), "AAA")

    build_season_sources(con)
    lines = metrics.batting_season_lines(con, 2025, 2026)
    assert [(line["season"], line["source"]) for line in lines] == [
        (2025, "lahman"),
        (2026, "retrosheet"),
    ]


def test_batting_lines_by_dates_include_both_end_dates(con):
    add_team(con, 2025, "AAA", "Alphas")
    for day in (1, 2, 3, 4):
        game_date = date(2025, 5, day)
        game_batting(con, f"AAA2025050{day}0", game_date, "AAA", hits=day)

    [line] = metrics.batting_lines_by_dates(con, date(2025, 5, 2), date(2025, 5, 3))
    assert (line["games"], line["hits"], line["source"]) == (2, 5, "retrosheet")


def test_pitching_lines_show_innings_and_rate_by_outs(con):
    add_team(con, 2025, "AAA", "Alphas")
    row = {"season": 2025, "player_id": "pitcp001", "team_id": "AAA", "stint": 1, "games": 30}
    insert(con, "fct_pitching_season", row | PITCHING | {"outs_pitched": 487, "earned_runs": 50})

    build_season_sources(con)
    [line] = metrics.pitching_season_lines(con, 2025, 2025)
    assert line["innings_pitched"] == "162.1"
    assert line["earned_run_average"] == round(27 * 50 / 487, 2)
    assert line["whip"] == round(3 * 6 / 487, 2)


def test_pitcher_with_no_outs_has_no_era(con):
    insert(
        con,
        "fct_pitching_game",
        {"season": 2025, "game_id": "AAA202505010", "team_id": "AAA", "player_id": "pitcp001"}
        | {"game_date": date(2025, 5, 1)}
        | PITCHING
        | {"outs_pitched": 0, "earned_runs": 3},
    )
    [line] = metrics.pitching_lines_by_dates(con, date(2025, 5, 1), date(2025, 5, 1))
    assert (line["innings_pitched"], line["earned_run_average"]) == ("0.0", None)


def test_standings_games_behind_last_10_and_streak(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    # Alphas win the first 9 games and lose the last 3: 9-3, Betas 3-9.
    for day in range(1, 13):
        add_game(con, f"AAA2025050{day:02}", date(2025, 5, day), "AAA", "BBB", home_won=day <= 9)

    rows = metrics.standings(con, date(2025, 5, 1), date(2025, 5, 31))
    alphas, betas = one(rows, team_id="AAA"), one(rows, team_id="BBB")
    assert (alphas["wins"], alphas["losses"], alphas["winning_percentage"]) == (9, 3, 0.75)
    assert (alphas["games_behind"], betas["games_behind"]) == (0, 6)
    assert (alphas["last_10_wins"], alphas["last_10_losses"]) == (7, 3)
    assert (alphas["streak"], betas["streak"]) == ("L3", "W3")
    assert alphas["source"] == "retrosheet"


def test_standings_put_the_second_game_of_a_doubleheader_last(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    add_game(con, "AAA202505011", date(2025, 5, 1), "AAA", "BBB", home_won=True, game_number=1)
    add_game(con, "AAA202505012", date(2025, 5, 1), "AAA", "BBB", home_won=False, game_number=2)
    rows = metrics.standings(con, date(2025, 5, 1), date(2025, 5, 1))
    assert one(rows, team_id="AAA")["streak"] == "L1"


def test_teams_tied_for_the_division_lead_are_both_zero_games_behind(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    add_game(con, "AAA202505010", date(2025, 5, 1), "AAA", "BBB", home_won=True)
    add_game(con, "AAA202505020", date(2025, 5, 2), "AAA", "BBB", home_won=False)
    rows = metrics.standings(con, date(2025, 5, 1), date(2025, 5, 2))
    assert [row["games_behind"] for row in rows] == [0, 0]


def test_standings_refuse_a_range_across_seasons(con):
    with pytest.raises(ValueError, match="one season"):
        metrics.standings(con, date(2025, 9, 1), date(2026, 4, 30))


def test_season_dates_and_latest_season_come_from_loaded_games(con):
    with pytest.raises(ValueError, match="no games"):
        metrics.latest_season(con)
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    add_game(con, "AAA202504010", date(2025, 4, 1), "AAA", "BBB", home_won=True)
    add_game(con, "AAA202509280", date(2025, 9, 28), "AAA", "BBB", home_won=True)
    assert metrics.latest_season(con) == 2025
    assert metrics.season_dates(con, 2025) == (date(2025, 4, 1), date(2025, 9, 28))


def test_lahman_is_complete_when_it_has_every_team_and_game(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    add_game(con, "AAA202505010", date(2025, 5, 1), "AAA", "BBB", home_won=True)
    assert source_of(con, 2025) == "lahman"


def test_a_partial_lahman_release_is_not_complete(con):
    add_team(con, 2026, "AAA", "Alphas", lahman_games=1)
    add_team(con, 2026, "BBB", "Betas", lahman_games=1)
    add_game(con, "AAA202604010", date(2026, 4, 1), "AAA", "BBB", home_won=True)
    add_game(con, "AAA202604020", date(2026, 4, 2), "AAA", "BBB", home_won=True)
    assert source_of(con, 2026) == "retrosheet"


def test_a_season_only_lahman_has_uses_lahman_and_one_only_retrosheet_has_does_not(con):
    add_team(con, 2024, "AAA", "Alphas")
    add_team(con, 2026, "AAA", "Alphas", lahman=False)
    add_team(con, 2026, "BBB", "Betas", lahman=False)
    add_game(con, "AAA202604010", date(2026, 4, 1), "AAA", "BBB", home_won=True)
    assert (source_of(con, 2024), source_of(con, 2026)) == ("lahman", "retrosheet")
    flags = con.execute("select season, lahman_complete from analytics.season_sources").fetchall()
    assert flags == [(2024, True), (2026, False)]
