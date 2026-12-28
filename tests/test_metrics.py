"""Tests for the Tier 1 metrics in sql/metrics/, using tiny hand-made analytics rows."""

from datetime import date, timedelta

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
            {"player_id": "battb001", "player_name": "Bo Batter"},
            {"player_id": "pitcq001", "player_name": "Quinn Pitcher"},
        )
        yield connection


def insert(con, table, *rows):
    for row in rows:
        names = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        con.execute(f"insert into analytics.{table} ({names}) values ({marks})", list(row.values()))


SEASON_TABLES = (
    "16_season_sources",
    "17_fct_batting_season_totals",
    "18_fct_pitching_season_totals",
    "19_fct_team_season_totals",
)


def build_season_tables(con):
    """Rebuild the source flag and the season totals tables from the rows a test inserted."""
    for name in SEASON_TABLES:
        con.execute((SQL_DIR / "analytics" / f"{name}.sql").read_text(encoding="utf-8"))


def source_of(con, season):
    build_season_tables(con)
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


def lahman_batting(con, season, team_id, stint, player="batta001", **counts):
    row = {"season": season, "player_id": player, "team_id": team_id, "stint": stint}
    insert(con, "fct_batting_season", row | {"games": 1} | BATTING | counts)


def game_batting(con, game_id, game_date, team_id, player="batta001", **counts):
    row = {"season": game_date.year, "game_id": game_id, "team_id": team_id}
    row |= {"player_id": player, "game_date": game_date}
    insert(con, "fct_batting_game", row | BATTING | counts)


def lahman_pitching(con, season, team_id, stint, player="pitcp001", **counts):
    row = {"season": season, "player_id": player, "team_id": team_id, "stint": stint}
    insert(con, "fct_pitching_season", row | {"games": 1} | PITCHING | counts)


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

    build_season_tables(con)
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
    build_season_tables(con)
    [line] = metrics.batting_season_lines(con, 2025, 2025)
    assert line["on_base_percentage"] == round(7 / 14, 3)
    assert line["slugging_percentage"] == round(10 / 10, 3)  # TB = 4 + 1 + 2 + 3
    assert line["on_base_plus_slugging"] == round(7 / 14 + 1, 3)


def test_rates_with_a_zero_denominator_are_null_not_zero(con):
    add_team(con, 2025, "AAA", "Alphas")
    lahman_batting(con, 2025, "AAA", 1, plate_appearances=0, at_bats=0, hits=0, walks=0)
    build_season_tables(con)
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

    build_season_tables(con)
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

    build_season_tables(con)
    [line] = metrics.batting_season_lines(con, 2026, 2026)
    assert (line["source"], line["at_bats"]) == ("retrosheet", 4)


def test_each_season_picks_its_own_source(con):
    add_team(con, 2025, "AAA", "Alphas")
    lahman_batting(con, 2025, "AAA", 1)
    add_team(con, 2026, "AAA", "Alphas", lahman=False)
    add_team(con, 2026, "BBB", "Betas", lahman=False)
    add_game(con, "AAA202604010", date(2026, 4, 1), "AAA", "BBB", home_won=True)
    game_batting(con, "AAA202604010", date(2026, 4, 1), "AAA")

    build_season_tables(con)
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

    build_season_tables(con)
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
    with pytest.raises(ValueError, match="no games"):
        metrics.loaded_seasons(con)
    add_game(con, "AAA202404010", date(2024, 4, 1), "AAA", "BBB", home_won=True)
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    add_game(con, "AAA202504010", date(2025, 4, 1), "AAA", "BBB", home_won=True)
    add_game(con, "AAA202509280", date(2025, 9, 28), "AAA", "BBB", home_won=True)
    assert metrics.latest_season(con) == 2025
    assert metrics.loaded_seasons(con) == [2025, 2024]
    assert metrics.season_dates(con, 2025) == (date(2025, 4, 1), date(2025, 9, 28))


def test_team_qualifiers_count_each_teams_games_between_the_dates(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    add_team(con, 2025, "CCC", "Gammas")
    add_game(con, "AAA202506010", date(2025, 6, 1), "AAA", "BBB", home_won=True)
    add_game(con, "AAA202506011", date(2025, 6, 1), "AAA", "BBB", True, game_number=1)
    add_game(con, "CCC202506020", date(2025, 6, 2), "CCC", "AAA", home_won=False)
    add_game(con, "CCC202507010", date(2025, 7, 1), "CCC", "BBB", home_won=False)  # after
    rows = metrics.team_qualifiers(con, date(2025, 6, 1), date(2025, 6, 30))
    assert [(r["team_id"], r["team_games"]) for r in rows] == [("AAA", 3), ("BBB", 2), ("CCC", 1)]
    assert [r["qualifying_plate_appearances"] for r in rows] == [9, 6, 3]  # round(3.1 x games)
    assert [r["qualifying_outs"] for r in rows] == [9, 6, 3]


def test_the_all_star_break_is_the_longest_july_gap_in_the_schedule(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    for day in (date(2025, 3, 18), date(2025, 3, 27), date(2025, 7, 10), date(2025, 7, 11),
                date(2025, 7, 13), date(2025, 7, 18), date(2025, 7, 19)):  # fmt: skip
        add_game(con, f"AAA{day:%Y%m%d}0", day, "AAA", "BBB", home_won=True)
    # The 9-day gap in March is longer, but the break is the one in July.
    assert metrics.all_star_break(con, 2025) == (date(2025, 7, 13), date(2025, 7, 18))
    assert metrics.all_star_break(con, 2024) is None  # nothing loaded: no halves offered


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


def test_totals_add_up_lahman_stints_with_the_same_team(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas", league="NL")
    lahman_batting(con, 2025, "AAA", 1, league="AL", hits=1)
    lahman_batting(con, 2025, "BBB", 2, league="NL", hits=2)
    lahman_batting(con, 2025, "AAA", 3, league="AL", hits=4)  # came back
    build_season_tables(con)
    rows = con.execute(
        "select team_id, league, team_order, hits, source "
        "from analytics.fct_batting_season_totals order by team_order"
    ).fetchall()
    assert rows == [("AAA", "AL", 1, 5, "lahman"), ("BBB", "NL", 2, 2, "lahman")]


def test_team_totals_fall_back_to_game_lines_and_the_pitchers_earned_runs(con):
    add_team(con, 2026, "AAA", "Alphas", lahman=False)
    add_team(con, 2026, "BBB", "Betas", lahman=False)
    add_game(con, "AAA202604010", date(2026, 4, 1), "AAA", "BBB", home_won=True)
    con.execute(
        "update analytics.fct_team_game set team_earned_runs = 1, runs = 3, outs_pitched = 36"
    )
    for player in ("pitcp001", "pitcq001"):
        insert(
            con,
            "fct_pitching_game",
            {"season": 2026, "game_id": "AAA202604010", "team_id": "AAA", "player_id": player}
            | {"game_date": date(2026, 4, 1)}
            | PITCHING,
        )
    build_season_tables(con)
    alphas = one(metrics.team_season_lines(con, 2026, 2026), team_id="AAA")
    assert (alphas["source"], alphas["games"], alphas["wins"], alphas["runs"]) == (
        "retrosheet",
        1,
        1,
        3,
    )
    assert alphas["earned_run_average"] == round(27 * 4 / 36, 2)  # 2 + 2 earned runs, 36 outs


def add_leaders_season(con):
    """Two AL teams and one NL team, all 162 games; 502 PA or 486 outs qualifies."""
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    add_team(con, 2025, "CCC", "Gammas", league="NL")


def test_rate_leaders_need_qualifying_but_counting_leaders_do_not(con):
    add_leaders_season(con)
    lahman_batting(
        con,
        2025,
        "AAA",
        1,
        "batta001",
        league="AL",
        plate_appearances=502,
        at_bats=450,
        hits=135,
        home_runs=10,
    )  # .300, qualified
    lahman_batting(
        con,
        2025,
        "BBB",
        1,
        "battb001",
        league="AL",
        plate_appearances=501,
        at_bats=450,
        hits=180,
        home_runs=20,
    )  # .400, one PA short
    build_season_tables(con)
    average = metrics.batting_leaders(con, 2025, "batting_average")
    assert [(r["player_name"], r["value"]) for r in average] == [("Ann Batter", 0.3)]
    assert average[0]["qualifying_plate_appearances"] == 502
    homers = metrics.batting_leaders(con, 2025, "home_runs")
    assert [(r["rank"], r["player_name"]) for r in homers] == [(1, "Bo Batter"), (2, "Ann Batter")]


def test_league_leaders_count_only_that_leagues_stats(con):
    add_leaders_season(con)
    lahman_batting(con, 2025, "AAA", 1, "batta001", league="AL", home_runs=10)
    lahman_batting(con, 2025, "CCC", 2, "batta001", league="NL", home_runs=25)
    lahman_batting(con, 2025, "BBB", 1, "battb001", league="AL", home_runs=20)
    build_season_tables(con)
    values = {
        league: [
            (r["player_name"], r["value"])
            for r in metrics.batting_leaders(con, 2025, "home_runs", league=league)
        ]
        for league in ("MLB", "AL", "NL")
    }
    assert values["MLB"] == [("Ann Batter", 35), ("Bo Batter", 20)]
    assert values["AL"] == [("Bo Batter", 20), ("Ann Batter", 10)]
    assert values["NL"] == [("Ann Batter", 25)]


def test_a_traded_player_qualifies_on_the_most_games_any_of_his_teams_played(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas", lahman_games=100)
    lahman_batting(con, 2025, "AAA", 1, league="AL", plate_appearances=250)
    lahman_batting(con, 2025, "BBB", 2, league="AL", plate_appearances=251)
    build_season_tables(con)
    assert metrics.batting_leaders(con, 2025, "batting_average") == []  # 501 < 502


def test_leaders_keep_everyone_tied_with_the_last_place(con):
    add_leaders_season(con)
    lahman_batting(con, 2025, "AAA", 1, "batta001", league="AL", stolen_bases=30)
    lahman_batting(con, 2025, "BBB", 1, "battb001", league="AL", stolen_bases=30)
    build_season_tables(con)
    leaders = metrics.batting_leaders(con, 2025, "stolen_bases", limit=1)
    assert [r["rank"] for r in leaders] == [1, 1]


def test_era_leaders_rank_lowest_first_and_need_an_inning_per_team_game(con):
    add_leaders_season(con)
    lahman_pitching(
        con, 2025, "AAA", 1, "pitcp001", league="AL", outs_pitched=486, earned_runs=54
    )  # 3.00
    lahman_pitching(
        con, 2025, "BBB", 1, "pitcq001", league="AL", outs_pitched=600, earned_runs=50
    )  # 2.25
    lahman_pitching(con, 2025, "CCC", 1, "pitcp001", league="NL", outs_pitched=0, earned_runs=0)
    build_season_tables(con)
    era = metrics.pitching_leaders(con, 2025, "earned_run_average")
    assert [(r["player_name"], r["value"]) for r in era] == [
        ("Quinn Pitcher", 2.25),
        ("Pat Pitcher", 3.0),
    ]
    innings = metrics.pitching_leaders(con, 2025, "innings_pitched", league="AL")
    assert [(r["value"], r["innings_pitched"]) for r in innings] == [(600, "200.0"), (486, "162.0")]


def test_date_leaders_qualify_on_team_games_between_the_dates(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    for day in (1, 2, 3):
        add_game(con, f"AAA2025050{day}0", date(2025, 5, day), "AAA", "BBB", home_won=True)
        game_batting(
            con,
            f"AAA2025050{day}0",
            date(2025, 5, day),
            "AAA",
            plate_appearances=4 if day < 3 else 1,
        )
    # Alphas played 3 games, so 9 PA qualify (3.1 * 3 = 9.3); 9 PA from 4 + 4 + 1.
    leaders = metrics.batting_leaders_by_dates(
        con, date(2025, 5, 1), date(2025, 5, 3), "batting_average"
    )
    assert [(r["qualifying_plate_appearances"], r["plate_appearances"]) for r in leaders] == [
        (9, 9)
    ]
    assert (
        metrics.batting_leaders_by_dates(con, date(2025, 5, 2), date(2025, 5, 3), "batting_average")
        == []
    )  # 2 team games need 6 PA; he has 5


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"stat": "hits"}, "unknown stat"),
        ({"stat": "home_runs", "league": "XL"}, "unknown league"),
        ({"stat": "home_runs", "limit": 0}, "limit"),
    ],
)
def test_leaders_refuse_unknown_choices(con, kwargs, message):
    stat = kwargs.pop("stat")
    with pytest.raises(ValueError, match=message):
        metrics.batting_leaders(con, 2025, stat, **kwargs)


def advanced(con, player, *, batting=None, pitching=None, season=2025):
    """FanGraphs rows: batting=(fwar, woba, wrc_plus), pitching=(fwar, fip)."""
    if batting:
        fwar, woba, wrc_plus = batting
        insert(
            con,
            "fct_advanced_batting_season",
            {"season": season, "player_id": player, "fwar": fwar, "woba": woba}
            | {"wrc_plus": wrc_plus},
        )
    if pitching:
        fwar, fip = pitching
        insert(
            con,
            "fct_advanced_pitching_season",
            {"season": season, "player_id": player, "fwar": fwar, "fip": fip},
        )


def test_a_two_way_players_fwar_is_batting_plus_pitching(con):
    add_leaders_season(con)
    lahman_batting(con, 2025, "AAA", 1, "batta001", league="AL", plate_appearances=600)
    lahman_pitching(con, 2025, "AAA", 1, "batta001", league="AL", outs_pitched=150)
    lahman_batting(con, 2025, "BBB", 1, "battb001", league="AL", plate_appearances=600)
    advanced(con, "batta001", batting=(4.04, 0.3812, 151.6), pitching=(1.98, 3.456))
    advanced(con, "battb001", batting=(5.5, 0.35, 130.0))
    advanced(con, "pitcp001", pitching=(-0.3, 5.0))  # pitched but no totals row: still listed
    build_season_tables(con)

    lines = {line["player_name"]: line for line in metrics.advanced_season_lines(con, 2025, 2025)}
    ann = lines["Ann Batter"]
    assert (ann["batting_fwar"], ann["pitching_fwar"], ann["fwar"]) == (4.0, 2.0, 6.0)
    assert (ann["woba"], ann["wrc_plus"], ann["fip"]) == (0.381, 152, 3.46)
    assert (ann["plate_appearances"], ann["outs_pitched"]) == (600, 150)
    assert (ann["source"], ann["counts_source"]) == ("fangraphs", "lahman")
    assert lines["Pat Pitcher"]["woba"] is None
    assert lines["Pat Pitcher"]["fwar"] == -0.3

    war = metrics.advanced_leaders(con, 2025, "fwar")  # no qualifier
    assert [(r["player_name"], r["value"]) for r in war] == [
        ("Ann Batter", 6.0),
        ("Bo Batter", 5.5),
        ("Pat Pitcher", -0.3),
    ]
    assert {r["source"] for r in war} == {"fangraphs"}


def test_fangraphs_rate_leaders_use_the_same_qualifiers(con):
    add_leaders_season(con)
    lahman_batting(con, 2025, "AAA", 1, "batta001", league="AL", plate_appearances=502)
    lahman_batting(con, 2025, "BBB", 1, "battb001", league="AL", plate_appearances=501)
    lahman_pitching(con, 2025, "AAA", 1, "pitcp001", league="AL", outs_pitched=486)
    lahman_pitching(con, 2025, "BBB", 1, "pitcq001", league="AL", outs_pitched=485)
    advanced(con, "batta001", batting=(3.0, 0.340, 120.4))
    advanced(con, "battb001", batting=(4.0, 0.400, 160.0))  # one PA short
    advanced(con, "pitcp001", pitching=(3.0, 3.50))
    advanced(con, "pitcq001", pitching=(4.0, 2.00))  # one out short
    build_season_tables(con)

    for stat, value in (("woba", 0.34), ("wrc_plus", 120)):
        rows = metrics.advanced_leaders(con, 2025, stat)
        assert [(r["player_name"], r["value"]) for r in rows] == [("Ann Batter", value)]
        assert rows[0]["qualifying_plate_appearances"] == 502
    fip = metrics.advanced_leaders(con, 2025, "fip")
    assert [(r["player_name"], r["value"], r["qualifying_outs"]) for r in fip] == [
        ("Pat Pitcher", 3.5, 486)
    ]


def test_fip_leaders_rank_lowest_first_with_ties_at_two_places(con):
    add_leaders_season(con)
    for player, fip in (("pitcp001", 3.104), ("pitcq001", 3.096), ("batta001", 2.5)):
        lahman_pitching(con, 2025, "AAA", 1, player, league="AL", outs_pitched=500)
        advanced(con, player, pitching=(1.0, fip))
    build_season_tables(con)
    fip = metrics.advanced_leaders(con, 2025, "fip", limit=2)
    assert [(r["rank"], r["value"]) for r in fip] == [(1, 2.5), (2, 3.1), (2, 3.1)]


def test_advanced_leaders_refuse_an_unknown_stat(con):
    with pytest.raises(ValueError, match="unknown stat"):
        metrics.advanced_leaders(con, 2025, "xwoba")


def pitch(con, game_date, *, batter="batta001", pitcher="pitcp001", teams=("AAA", "CCC"), **cols):
    """One pitch; teams are (batting, fielding). A ball unless cols say otherwise."""
    row = {"season": game_date.year, "game_id": f"G{game_date:%m%d}", "game_date": game_date}
    row |= {"batter_id": batter, "pitcher_id": pitcher}
    row |= {"batting_team_id": teams[0], "fielding_team_id": teams[1], "pitch_result": "ball"}
    insert(con, "fct_pitches", row | cols)


def ball_in_play(con, game_date, exit_velocity, xwoba, *, bunt=False, **kwargs):
    """A ball in play; exit_velocity None means Statcast didn't track it."""
    hard = None if exit_velocity is None else int(exit_velocity >= 95)
    cols = {"pitch_result": "in_play", "exit_velocity": exit_velocity, "is_hard_hit": hard}
    cols |= {"is_bunt": bunt, "expected_woba_value": xwoba, "expected_woba_denominator": 1}
    pitch(con, game_date, **cols, **kwargs)


def strikeout(con, game_date, **kwargs):
    cols = {"pitch_result": "strike", "expected_woba_value": 0.0, "expected_woba_denominator": 1}
    pitch(con, game_date, **cols, **kwargs)


def test_savant_formulas_sum_before_dividing(con):
    add_leaders_season(con)
    day = date(2025, 5, 1)
    ball_in_play(con, day, 100.0, 1.2)
    ball_in_play(con, day, 90.0, 0.3)
    ball_in_play(con, day, 60.0, 0.1, bunt=True)  # not in exit velocity
    ball_in_play(con, day, None, 0.5)  # untracked: in hard-hit rate's denominator only
    strikeout(con, day)
    pitch(con, day)  # a ball: not a plate appearance's last pitch

    [line] = metrics.savant_season_lines(con, 2025, 2025)
    assert line["player_name"] == "Ann Batter"
    assert line["teams"] == "Alphas"
    assert (line["pitches"], line["balls_in_play"], line["measured_balls_in_play"]) == (6, 4, 2)
    assert line["xwoba"] == round(2.1 / 5, 3)  # not the average of each pitch's value
    assert line["average_exit_velocity"] == 95.0
    assert line["hard_hit_rate"] == 25.0  # 1 of 4 balls in play
    assert line["source"] == "savant"

    [allowed] = metrics.savant_season_lines(con, 2025, 2025, role="pitcher")
    assert (allowed["player_name"], allowed["teams"]) == ("Pat Pitcher", "Gammas")
    assert allowed["xwoba"] == line["xwoba"]


def test_savant_lines_by_dates_include_both_end_dates(con):
    add_leaders_season(con)
    for day in (1, 2, 3, 4):
        ball_in_play(con, date(2025, 5, day), 90.0 + day, 0.4)
    [line] = metrics.savant_lines_by_dates(con, date(2025, 5, 2), date(2025, 5, 3))
    assert (line["balls_in_play"], line["average_exit_velocity"]) == (2, 92.5)


def test_savant_leaders_qualify_on_the_season_totals(con):
    add_leaders_season(con)
    lahman_batting(con, 2025, "AAA", 1, "batta001", league="AL", plate_appearances=502)
    lahman_batting(con, 2025, "BBB", 1, "battb001", league="AL", plate_appearances=501)
    day = date(2025, 5, 1)
    ball_in_play(con, day, 100.0, 0.6)
    ball_in_play(con, day, 110.0, 0.9, batter="battb001", teams=("BBB", "CCC"))  # not qualified
    build_season_tables(con)
    rows = metrics.savant_leaders(con, 2025, "average_exit_velocity")
    assert [(r["player_name"], r["value"]) for r in rows] == [("Ann Batter", 100.0)]
    row = rows[0]
    assert (row["plate_appearances"], row["qualifying_plate_appearances"]) == (502, 502)
    assert row["outs_pitched"] is None
    assert (row["source"], row["counts_source"]) == ("savant", "lahman")


def test_savant_pitcher_leaders_rank_lowest_allowed_first(con):
    add_leaders_season(con)
    lahman_pitching(con, 2025, "CCC", 1, "pitcp001", league="NL", outs_pitched=486)
    lahman_pitching(con, 2025, "CCC", 2, "pitcq001", league="NL", outs_pitched=486)
    day = date(2025, 5, 1)
    ball_in_play(con, day, 100.0, 0.5)
    ball_in_play(con, day, 90.0, 0.3, pitcher="pitcq001")
    build_season_tables(con)
    rows = metrics.savant_leaders(con, 2025, "xwoba", role="pitcher", league="NL")
    assert [(r["player_name"], r["value"]) for r in rows] == [
        ("Quinn Pitcher", 0.3),
        ("Pat Pitcher", 0.5),
    ]
    assert (rows[0]["qualifying_outs"], rows[0]["innings_pitched"]) == (486, "162.0")
    assert metrics.savant_leaders(con, 2025, "xwoba", role="pitcher", league="AL") == []


def test_savant_league_leaders_count_only_that_leagues_pitches(con):
    add_leaders_season(con)
    lahman_batting(con, 2025, "AAA", 1, "batta001", league="AL", plate_appearances=502)
    lahman_batting(con, 2025, "CCC", 2, "batta001", league="NL", plate_appearances=502)
    ball_in_play(con, date(2025, 5, 1), 100.0, 0.6)  # for the Alphas (AL)
    ball_in_play(con, date(2025, 8, 1), 90.0, 0.4, teams=("CCC", "AAA"))  # for the Gammas (NL)
    build_season_tables(con)
    values = {
        league: [r["value"] for r in metrics.savant_leaders(con, 2025, "xwoba", league=league)]
        for league in ("MLB", "AL", "NL")
    }
    assert values == {"MLB": [0.5], "AL": [0.6], "NL": [0.4]}
    [both] = metrics.savant_leaders(con, 2025, "xwoba")
    assert both["teams"] == "Alphas, Gammas"


def test_savant_date_leaders_qualify_on_team_games_between_the_dates(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    for day in (1, 2, 3):
        game_date = date(2025, 5, day)
        add_game(con, f"AAA2025050{day}0", game_date, "AAA", "BBB", home_won=True)
        pa = 4 if day < 3 else 1
        game_batting(con, f"AAA2025050{day}0", game_date, "AAA", plate_appearances=pa)
        ball_in_play(con, game_date, 100.0, 0.5, teams=("AAA", "BBB"))
    # 3 team games need 9 PA (3.1 * 3 = 9.3); he has 4 + 4 + 1.
    [row] = metrics.savant_leaders_by_dates(
        con, date(2025, 5, 1), date(2025, 5, 3), "hard_hit_rate"
    )
    assert (row["value"], row["qualifying_plate_appearances"], row["counts_source"]) == (
        100.0,
        9,
        "retrosheet",
    )
    # 2 team games need 6 PA; he has 5.
    assert metrics.savant_leaders_by_dates(con, date(2025, 5, 2), date(2025, 5, 3), "xwoba") == []


def test_savant_metrics_refuse_an_unknown_role(con):
    with pytest.raises(ValueError, match="unknown role"):
        metrics.savant_leaders(con, 2025, "xwoba", role="catcher")
    with pytest.raises(ValueError, match="unknown role"):
        metrics.savant_season_lines(con, 2025, 2025, role="fielder")


def record(con, team, wins, losses, *, opponent="NNN", start=date(2025, 5, 1)):
    """Give a team a record in home games against one opponent, a game a day."""
    for n in range(wins + losses):
        day = start + timedelta(days=n)
        add_game(con, f"{team}{day:%Y%m%d}0", day, team, opponent, home_won=n < wins)


def add_league(con, records):
    """AL teams {team_id: (division, wins, losses)}, all playing an NL team."""
    add_team(con, 2025, "NNN", "Nobodies", league="NL")
    for team, (division, wins, losses) in records.items():
        add_team(con, 2025, team, team, division=division)
        record(con, team, wins, losses)
    return metrics.standings(con, date(2025, 5, 1), date(2025, 9, 28), group_by="league")


def test_standings_measure_games_behind_from_the_group_leader(con):
    rows = add_league(con, {"EA1": ("East", 10, 2), "EA2": ("East", 9, 3), "WE1": ("West", 8, 4)})
    by_team = {row["team_id"]: row["games_behind"] for row in rows}
    assert (by_team["EA1"], by_team["EA2"], by_team["WE1"]) == (0, 1, 2)
    division = metrics.standings(con, date(2025, 5, 1), date(2025, 9, 28))
    assert one(division, team_id="WE1")["games_behind"] == 0
    mlb = metrics.standings(con, date(2025, 5, 1), date(2025, 9, 28), group_by="mlb")
    assert [row["team_id"] for row in mlb][:2] == ["EA1", "EA2"]
    assert one(mlb, team_id="NNN")["games_behind"] == ((10 - 2) - (9 - 27)) / 2


def test_the_top_three_non_leaders_hold_wild_cards(con):
    rows = add_league(
        con,
        {
            "EA1": ("East", 10, 2),
            "EA2": ("East", 9, 3),
            "EA3": ("East", 5, 7),
            "WE1": ("West", 8, 4),
            "WE2": ("West", 7, 5),
            "WE3": ("West", 6, 6),
        },
    )
    al = {row["team_id"]: row for row in rows if row["league"] == "AL"}
    assert [t for t, row in al.items() if row["is_division_leader"]] == ["EA1", "WE1"]
    race = {
        t: (row["wild_card_rank"], row["holds_wild_card"], row["wild_card_games_behind"])
        for t, row in al.items()
        if not row["is_division_leader"]
    }
    assert race == {
        "EA2": (1, True, -4),
        "WE2": (2, True, -2),
        "WE3": (3, True, -1),
        "EA3": (4, False, 1),
    }
    assert al["EA1"]["wild_card_games_behind"] is None
    assert not any(row["tied"] for row in al.values())


def test_a_tied_division_lead_takes_a_wild_card_spot_and_ties_stay_ties(con):
    rows = add_league(
        con,
        {
            "EA1": ("East", 8, 4),
            "EA2": ("East", 8, 4),  # tied for the East: one of them is really a wild card
            "EA3": ("East", 6, 6),
            "WE1": ("West", 9, 3),
            "WE2": ("West", 7, 5),
            "WE3": ("West", 6, 6),
            "WE4": ("West", 2, 10),
        },
    )
    al = {row["team_id"]: row for row in rows if row["league"] == "AL"}
    assert al["EA1"]["tied"] and al["EA2"]["tied"] and not al["WE1"]["tied"]
    race = {
        t: (row["holds_wild_card"], row["wild_card_games_behind"], row["tied"])
        for t, row in al.items()
        if not row["is_division_leader"]
    }
    # Two spots left; EA3 and WE3 tie for the second, so both hold one and both are marked tied.
    assert race == {
        "WE2": (True, -5, False),
        "EA3": (True, -4, True),
        "WE3": (True, -4, True),
        "WE4": (False, 4, False),
    }


def test_standings_refuse_an_unknown_group(con):
    with pytest.raises(ValueError, match="unknown standings group"):
        metrics.standings(con, date(2025, 5, 1), date(2025, 5, 2), group_by="conference")


def test_batting_and_pitching_fwar_leaders_rank_one_side_each(con):
    add_leaders_season(con)
    advanced(con, "batta001", batting=(4.04, 0.38, 150.0), pitching=(1.98, 3.4))
    advanced(con, "battb001", batting=(5.5, 0.35, 130.0))
    advanced(con, "pitcp001", pitching=(2.5, 3.0))
    build_season_tables(con)
    batting = metrics.advanced_leaders(con, 2025, "batting_fwar")
    pitching = metrics.advanced_leaders(con, 2025, "pitching_fwar")
    assert [(r["player_name"], r["value"]) for r in batting] == [
        ("Bo Batter", 5.5),
        ("Ann Batter", 4.0),
    ]
    assert [(r["player_name"], r["value"], r["fwar"]) for r in pitching] == [
        ("Pat Pitcher", 2.5, 2.5),
        ("Ann Batter", 2.0, 6.0),
    ]


def test_statcast_lines_split_by_team(con):
    add_leaders_season(con)
    ball_in_play(con, date(2025, 5, 1), 100.0, 0.6)  # Alphas bat against the Gammas
    ball_in_play(con, date(2025, 8, 1), 90.0, 0.2, teams=("BBB", "CCC"))  # traded to the Betas
    whole = metrics.savant_season_lines(con, 2025, 2025)
    assert [(r["teams"], r["xwoba"], r["team_id"]) for r in whole] == [("Alphas, Betas", 0.4, None)]
    split = metrics.savant_season_lines(con, 2025, 2025, by_team=True)
    assert [(r["team_id"], r["teams"], r["xwoba"]) for r in split] == [
        ("AAA", "Alphas", 0.6),
        ("BBB", "Betas", 0.2),
    ]
    pitchers = metrics.savant_lines_by_dates(
        con, date(2025, 5, 1), date(2025, 8, 1), role="pitcher", by_team=True
    )
    assert [(r["team_id"], r["pitches"]) for r in pitchers] == [("CCC", 2)]


def game_pitching(con, game_id, game_date, team_id, player, outs):
    row = {"season": game_date.year, "game_id": game_id, "team_id": team_id}
    row |= {"player_id": player, "game_date": game_date, "outs_pitched": outs}
    insert(con, "fct_pitching_game", row)


def appearances(con, player, season, *, batting_games=0, pa=5, pitching_games=0, outs=3):
    for n in range(max(batting_games, pitching_games)):
        day = date(season, 4, 1) + timedelta(days=n)
        game_id = f"AAA{day:%Y%m%d}{player[-1]}"
        if n < batting_games:
            game_batting(con, game_id, day, "AAA", player, plate_appearances=pa)
        if n < pitching_games:
            game_pitching(con, game_id, day, "AAA", player, outs)


def test_player_roles_follow_mlbs_two_way_rule(con):
    appearances(con, "batta001", 2025, batting_games=20, pitching_games=20)  # 20 G, 60 outs
    appearances(con, "battb001", 2025, batting_games=30, pitching_games=19)  # 57 outs: short
    appearances(con, "pitcp001", 2025, batting_games=2, pitching_games=30)  # interleague PA
    appearances(con, "pitcq001", 2024, batting_games=20, pitching_games=20)  # two-way last year
    appearances(con, "pitcq001", 2025, pitching_games=3)
    roles = {r["player_id"]: r["role"] for r in metrics.player_roles(con, 2025)}
    assert roles == {
        "batta001": "two_way",
        "battb001": "batter",
        "pitcp001": "pitcher",
        "pitcq001": "two_way",
    }


def test_two_way_needs_games_with_three_plate_appearances(con):
    appearances(con, "batta001", 2025, batting_games=40, pa=2, pitching_games=20)
    assert metrics.player_roles(con, 2025)[0]["role"] == "batter"


# ---- Decisions 9 to 12 --------------------------------------------------------------------


def score(con, game_id, team_id, runs, runs_allowed):
    con.execute(
        "update analytics.fct_team_game set runs = ?, runs_allowed = ? "
        "where game_id = ? and team_id = ?",
        [runs, runs_allowed, game_id, team_id],
    )


def test_standings_add_runs_scored_allowed_and_differential(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    add_game(con, "AAA202505010", date(2025, 5, 1), "AAA", "BBB", home_won=True)
    add_game(con, "AAA202505020", date(2025, 5, 2), "AAA", "BBB", home_won=False)
    add_game(con, "AAA202505030", date(2025, 5, 3), "AAA", "BBB", home_won=True)
    for game_id, home, away in (
        ("AAA202505010", 5, 2),
        ("AAA202505020", 1, 3),
        ("AAA202505030", 7, 0),
    ):
        score(con, game_id, "AAA", home, away)
        score(con, game_id, "BBB", away, home)
    rows = metrics.standings(con, date(2025, 5, 1), date(2025, 5, 2))  # the third game is out
    alphas = one(rows, team_id="AAA")
    assert (alphas["runs_scored"], alphas["runs_allowed"], alphas["run_differential"]) == (6, 5, 1)
    assert one(rows, team_id="BBB")["run_differential"] == -1


def test_rows_carry_team_codes_beside_team_names_in_the_same_order(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas", league="NL")
    con.execute("update analytics.dim_teams set bbref_team_id = 'X' || team_id")
    lahman_batting(con, 2025, "BBB", 1)
    lahman_batting(con, 2025, "AAA", 2)
    add_game(con, "AAA202505010", date(2025, 5, 1), "AAA", "BBB", home_won=True)
    build_season_tables(con)
    [line] = metrics.batting_season_lines(con, 2025, 2025)
    assert (line["teams"], line["team_codes"]) == ("Betas, Alphas", "XBBB, XAAA")
    by_team = metrics.batting_season_lines(con, 2025, 2025, by_team=True)
    assert {(r["teams"], r["team_codes"]) for r in by_team} == {
        ("Alphas", "XAAA"),
        ("Betas", "XBBB"),
    }
    [leader] = metrics.batting_leaders(con, 2025, "home_runs")
    assert leader["team_codes"] == "XBBB, XAAA"
    standings = metrics.standings(con, date(2025, 5, 1), date(2025, 5, 1))
    assert one(standings, team_id="AAA")["team_code"] == "XAAA"
    [team] = [r for r in metrics.team_season_lines(con, 2025, 2025) if r["team_id"] == "AAA"]
    assert team["team_code"] == "XAAA"


def test_advanced_pitching_adds_innings_and_era_from_the_season_totals(con):
    add_leaders_season(con)
    lahman_pitching(con, 2025, "AAA", 1, "pitcp001", league="AL", outs_pitched=487, earned_runs=54)
    lahman_batting(con, 2025, "AAA", 1, "batta001", league="AL", plate_appearances=600)
    advanced(con, "pitcp001", pitching=(3.0, 3.5))
    advanced(con, "batta001", batting=(4.0, 0.35, 130.0))
    build_season_tables(con)
    lines = {r["player_id"]: r for r in metrics.advanced_season_lines(con, 2025, 2025)}
    pitcher = lines["pitcp001"]
    assert (pitcher["innings_pitched"], pitcher["earned_run_average"]) == ("162.1", 2.99)
    assert (lines["batta001"]["innings_pitched"], lines["batta001"]["earned_run_average"]) == (
        None,
        None,
    )
    [leader] = metrics.advanced_leaders(con, 2025, "fip")
    assert (leader["innings_pitched"], leader["earned_run_average"]) == ("162.1", 2.99)
    assert leader["counts_source"] == "lahman"  # ERA's source, not FanGraphs


def test_savant_leaderboards_add_pitches(con):
    add_leaders_season(con)
    lahman_batting(con, 2025, "AAA", 1, "batta001", league="AL", plate_appearances=502)
    day = date(2025, 5, 1)
    ball_in_play(con, day, 100.0, 0.6)
    strikeout(con, day)
    pitch(con, day)
    build_season_tables(con)
    [row] = metrics.savant_leaders(con, 2025, "xwoba")
    assert (row["pitches"], row["balls_in_play"]) == (3, 1)
    add_game(con, "AAA202505010", day, "AAA", "BBB", home_won=True)  # qualifies by dates
    game_batting(con, "AAA202505010", day, "AAA")
    [by_dates] = metrics.savant_leaders_by_dates(con, day, day, "xwoba")
    assert by_dates["pitches"] == 3
