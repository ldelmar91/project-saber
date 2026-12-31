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
        add_game(con, f"AAA2025050{day}0", game_date, "AAA", "BBB", home_won=True)
        game_batting(con, f"AAA2025050{day}0", game_date, "AAA", hits=day)
    build_season_tables(con)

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
    build_season_tables(con)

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


def on(rows, day, team_id):
    """A team's (wins, losses, games above .500, games behind) in standings_by_date."""
    row = one(rows, standings_date=date(2025, 5, day), team_id=team_id)
    return row["wins"], row["losses"], row["games_above_500"], row["games_behind"]


def test_standings_by_date_repeat_on_days_off_and_count_a_doubleheader_once(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    add_team(con, 2025, "CCC", "Gammas")
    add_team(con, 2025, "DDD", "Deltas", division="West")
    add_game(con, "AAA202505010", date(2025, 5, 1), "AAA", "BBB", home_won=True)
    # May 2 is a day off. May 3 is a doubleheader, swept. Gammas and Deltas start on May 4.
    add_game(con, "AAA202505031", date(2025, 5, 3), "AAA", "BBB", home_won=True, game_number=1)
    add_game(con, "AAA202505032", date(2025, 5, 3), "AAA", "BBB", home_won=True, game_number=2)
    add_game(con, "CCC202505040", date(2025, 5, 4), "CCC", "DDD", home_won=True)
    build_season_tables(con)
    rows = metrics.standings_by_date(con, date(2025, 5, 1), date(2025, 5, 4))
    assert len(rows) == 4 * 4  # every team on every date, from the first
    assert [on(rows, day, "AAA") for day in (1, 2, 3)] == [(1, 0, 1, 0), (1, 0, 1, 0), (3, 0, 3, 0)]
    assert [on(rows, day, "BBB") for day in (1, 2, 3)] == [
        (0, 1, -1, 1),
        (0, 1, -1, 1),
        (0, 3, -3, 3),
    ]
    assert [on(rows, day, "CCC") for day in (1, 3, 4)] == [
        (0, 0, 0, 0.5),
        (0, 0, 0, 1.5),
        (1, 0, 1, 1),
    ]
    assert on(rows, 4, "DDD") == (0, 1, -1, 0)  # alone in its division
    assert {row["source"] for row in rows} == {"retrosheet"}


def test_standings_by_date_count_ties_as_no_win_or_loss_and_share_a_tied_lead(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    add_game(con, "AAA202505010", date(2025, 5, 1), "AAA", "BBB", home_won=True)
    con.execute("update analytics.fct_team_game set wins = 0, losses = 0, ties = 1")
    rows = metrics.standings_by_date(con, date(2025, 5, 1), date(2025, 5, 1))
    assert on(rows, 1, "AAA") == on(rows, 1, "BBB") == (0, 0, 0, 0)
    assert [row["team_name"] for row in rows] == ["Alphas", "Betas"]


def test_standings_by_date_count_a_suspended_game_on_the_day_it_started(con):
    add_team(con, 2025, "AAA", "Alphas")
    add_team(con, 2025, "BBB", "Betas")
    add_game(con, "AAA202505010", date(2025, 5, 1), "AAA", "BBB", home_won=True)
    con.execute("update analytics.fct_games set completed_date = date '2025-05-03'")
    rows = metrics.standings_by_date(con, date(2025, 5, 1), date(2025, 5, 3))
    assert [on(rows, day, "AAA")[0] for day in (1, 2, 3)] == [1, 1, 1]


def test_standings_by_date_refuse_a_range_across_seasons(con):
    with pytest.raises(ValueError, match="one season"):
        metrics.standings_by_date(con, date(2025, 9, 1), date(2026, 4, 30))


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


def game_war(con, game_id, player, *, batting=None, pitching=None, team="AAA", day=None, pa=4):
    """One game's WAR for a player's batting, pitching or both."""
    day = day or date(2025, 5, 1)
    key = {"season": day.year, "game_id": game_id, "game_date": day, "team_id": team}
    key |= {"player_id": player}
    if batting is not None:
        row = key | {"plate_appearances": pa, "batter_war": batting}
        insert(con, "fct_batter_war_game", row)
    if pitching is not None:
        insert(con, "fct_pitcher_war_game", key | {"pitcher_war": pitching})


NO_PLAYS = {
    name: 0
    for name in (
        "plate_appearances", "at_bats", "hits", "singles", "doubles", "triples", "home_runs",
        "walks", "intentional_walks", "strikeouts", "hit_by_pitch", "sacrifice_flies",
    )
}  # fmt: skip
MAY = date(2025, 5, 1)


def plays(
    con, batter="batta001", pitcher="pitcp001", teams=("AAA", "CCC"), day=MAY, outs=0, **counts
):
    """One batting line and one pitching line for the same plays. teams: (batting, fielding).

    Hits and at-bats come from the counts given; `out_at_bats` adds hitless at-bats.
    """
    row = NO_PLAYS | {k: v for k, v in counts.items() if k != "out_at_bats"}
    row["hits"] = row["singles"] + row["doubles"] + row["triples"] + row["home_runs"]
    row["at_bats"] = row["hits"] + row["strikeouts"] + counts.get("out_at_bats", 0)
    row["plate_appearances"] = (
        row["at_bats"] + row["walks"] + row["hit_by_pitch"] + row["sacrifice_flies"]
    )
    key = {"season": day.year, "game_date": day}
    pitching = {
        "outs_pitched": outs, "batters_faced": row["plate_appearances"],
        "hits_allowed": row["hits"], "home_runs_allowed": row["home_runs"],
        "walks_allowed": row["walks"], "pitcher_strikeouts": row["strikeouts"],
        "hit_batters": row["hit_by_pitch"],
    }  # fmt: skip
    del row["singles"]  # the game tables leave singles to be worked out
    insert(con, "fct_batting_game", key | row | {"player_id": batter, "team_id": teams[0]})
    insert(con, "fct_pitching_game", key | pitching | {"player_id": pitcher, "team_id": teams[1]})


def add_constants(con, season=2025, parks=None, al=0.12, nl=0.12, **changes):
    """Round-number constants, neutral parks unless given, and each league's wRC per PA."""
    row = {"season": season, "league_woba": 0.3, "woba_scale": 1.25, "fip_constant": 3.0}
    row |= {"runs_per_plate_appearance": 0.12, "walk_weight": 0.7, "hit_by_pitch_weight": 0.8}
    row |= {"single_weight": 0.9, "double_weight": 1.2, "triple_weight": 1.6}
    insert(con, "season_constants", row | {"home_run_weight": 2.0} | changes)
    for team, factor in ({"AAA": 1.0, "BBB": 1.0, "CCC": 1.0} | (parks or {})).items():
        insert(con, "park_factors", {"season": season, "team_id": team, "park_factor": factor})
    for league, wrc in (("AL", al), ("NL", nl)):
        row = {"season": season, "league": league, "wrc_per_plate_appearance": wrc}
        insert(con, "league_baselines", row)


def test_total_war_is_batting_plus_pitching_for_any_dates_team_or_league(con):
    """Ann bats and pitches in both leagues, Bo only fields, and Pat only pitches."""
    add_leaders_season(con)
    add_constants(con)
    later = date(2025, 8, 1)
    for game, day, team in (("G1", MAY, "AAA"), ("G2", later, "CCC")):
        add_game(con, game, day, team, "BBB", True)
        for player in ("batta001", "battb001", "pitcp001"):
            game_batting(con, game, day, team, player)
    game_war(con, "G1", "batta001", batting=2.04, pitching=1.04)
    game_war(con, "G2", "batta001", batting=1.0, team="CCC", day=later)
    game_war(con, "G1", "battb001", batting=0.5, pa=0)  # a fielder who never batted
    game_war(con, "G1", "pitcp001", batting=0, pitching=-0.3, pa=0)  # never batted either
    for player, team in (("batta001", "AAA"), ("pitcp001", "AAA")):
        plays(con, "nobody", player, ("BBB", team), outs=3, out_at_bats=3)
    build_season_tables(con)

    def war(rows):
        return {r["player_id"]: (r["batter_war"], r["pitcher_war"], r["war"]) for r in rows}

    for lines in (
        metrics.advanced_season_lines(con, 2025, 2025),
        metrics.advanced_lines_by_dates(con, MAY, later),
    ):
        # Added before rounding: 3.04 + 1.04 is 4.1, where the rounded parts make 4.0.
        assert war(lines)["batta001"] == (3.0, 1.0, 4.1)
        assert war(lines)["battb001"] == (0.5, None, 0.5)
        assert war(lines)["pitcp001"] == (None, -0.3, -0.3)
    assert war(metrics.advanced_lines_by_dates(con, later, later))["batta001"] == (1.0, None, 1.0)
    for lines in (
        metrics.advanced_season_lines(con, 2025, 2025, by_team=True),
        metrics.advanced_lines_by_dates(con, MAY, later, by_team=True),
    ):
        mine = {r["team_id"]: r["war"] for r in lines if r["player_id"] == "batta001"}
        assert mine == {"AAA": 3.1, "CCC": 1.0}

    for leaders in (
        lambda stat, league: metrics.advanced_leaders(con, 2025, stat, league=league),
        lambda stat, league: metrics.advanced_leaders_by_dates(
            con, MAY, later, stat, league=league
        ),
    ):
        ranked = [(r["player_id"], r["value"]) for r in leaders("war", "MLB")]  # no minimum
        assert ranked == [("batta001", 4.1), ("battb001", 0.5), ("pitcp001", -0.3)]
        assert [r["player_id"] for r in leaders("batter_war", "MLB")] == ["batta001", "battb001"]
        assert [(r["player_id"], r["value"]) for r in leaders("war", "NL")] == [("batta001", 1.0)]


def test_calculated_rate_leaders_use_the_same_qualifiers(con):
    add_leaders_season(con)
    add_constants(con)
    lahman_batting(con, 2025, "AAA", 1, "batta001", league="AL", plate_appearances=502)
    lahman_batting(con, 2025, "BBB", 1, "battb001", league="AL", plate_appearances=501)
    lahman_pitching(con, 2025, "AAA", 1, "pitcp001", league="AL", outs_pitched=486)
    lahman_pitching(con, 2025, "BBB", 1, "pitcq001", league="AL", outs_pitched=485)
    plays(con, singles=30, out_at_bats=60, outs=60)
    plays(con, "battb001", "pitcq001", ("BBB", "CCC"), home_runs=9)  # one PA and one out short
    add_game(con, "G1", MAY, "AAA", "CCC", True)
    build_season_tables(con)

    for stat, value in (("woba", 0.3), ("wrc_plus", 100)):
        rows = metrics.advanced_leaders(con, 2025, stat)
        assert [(r["player_name"], r["value"]) for r in rows] == [("Ann Batter", value)]
        assert rows[0]["qualifying_plate_appearances"] == 502
    fip = metrics.advanced_leaders(con, 2025, "fip")
    assert [(r["player_name"], r["value"], r["qualifying_outs"]) for r in fip] == [
        ("Pat Pitcher", 3.0, 486)
    ]
    assert fip[0]["source"] == "retrosheet"


def test_fip_leaders_rank_lowest_first_with_ties_at_two_places(con):
    add_leaders_season(con)
    # FIP is 2.5, then 3.104 and 3.096, which both show as 3.10.
    # Each walk here is worth 3 runs over 1,500 innings.
    for player, walks in (("pitcp001", 302), ("pitcq001", 298), ("batta001", 0)):
        lahman_pitching(con, 2025, "AAA", 1, player, league="AL", outs_pitched=500)
        plays(con, "battb001", player, ("CCC", "AAA"), outs=4500, walks=walks)
    add_constants(con, fip_constant=2.5)
    build_season_tables(con)
    fip = metrics.advanced_leaders(con, 2025, "fip", limit=2)
    assert [(r["rank"], r["value"]) for r in fip] == [(1, 2.5), (2, 3.1), (2, 3.1)]


def test_calculated_batting_formulas(con):
    add_leaders_season(con)
    add_constants(con)
    plays(con, singles=10, doubles=4, triples=1, home_runs=5, strikeouts=20, out_at_bats=50)
    plays(con, walks=12, intentional_walks=2, hit_by_pitch=3, sacrifice_flies=5)
    add_game(con, "G1", MAY, "AAA", "CCC", True)
    build_season_tables(con)
    [line] = [r for r in metrics.advanced_season_lines(con, 2025, 2025) if r["woba"] is not None]
    # 90 AB, 110 PA. The two intentional walks count in BB% but not in wOBA.
    points = 0.7 * 10 + 0.8 * 3 + 0.9 * 10 + 1.2 * 4 + 1.6 * 1 + 2.0 * 5
    woba = points / (90 + 10 + 5 + 3)
    assert line["woba"] == round(woba, 3)
    assert line["wrc_plus"] == round(100 * ((woba - 0.3) / 1.25 + 0.12) / 0.12)
    assert line["isolated_power"] == round((4 + 2 + 15) / 90, 3)
    assert line["babip"] == round((20 - 5) / (90 - 20 - 5 + 5), 3)
    assert (line["walk_rate"], line["strikeout_rate"]) == (10.9, 18.2)
    assert line["walks_per_strikeout"] == 0.6
    assert (line["fip"], line["source"]) == (None, "retrosheet")


def test_calculated_pitching_formulas(con):
    add_leaders_season(con)
    add_constants(con)
    plays(con, singles=20, home_runs=4, strikeouts=30, out_at_bats=45, outs=75)
    plays(con, walks=8, intentional_walks=1, hit_by_pitch=2, sacrifice_flies=1, outs=6)
    [line] = [r for r in metrics.advanced_season_lines(con, 2025, 2025) if r["fip"] is not None]
    # 27 innings and 110 batters. Unlike wOBA, FIP counts the intentional walk.
    assert line["fip"] == round((13 * 4 + 3 * (8 + 2) - 2 * 30) / 27 + 3.0, 2)
    assert line["pitcher_babip"] == round((24 - 4) / (110 - 8 - 2 - 30 - 4), 3)
    assert (line["pitcher_walk_rate"], line["pitcher_strikeout_rate"]) == (7.3, 27.3)
    assert line["woba"] is None


def test_wrc_plus_uses_each_teams_own_park_and_league(con):
    """Regression: a traded player's whole wOBA used with each park missed by up to a point."""
    add_leaders_season(con)
    add_constants(con, parks={"AAA": 1.1, "CCC": 0.9}, al=0.12, nl=0.10)
    plays(con, home_runs=20, out_at_bats=80)  # Alphas: .400 wOBA in a hitters' park
    plays(con, teams=("CCC", "BBB"), day=date(2025, 8, 1), singles=60, out_at_bats=240)  # .180
    alphas = 100 * ((0.4 - 0.3) / 1.25 + 0.12 * 0.9) / 0.12
    gammas = 100 * ((0.18 - 0.3) / 1.25 + 0.12 * 1.1) / 0.10
    start, end = MAY, date(2025, 8, 1)
    [total] = [r for r in metrics.advanced_lines_by_dates(con, start, end) if r["woba"]]
    assert total["wrc_plus"] == round((100 * alphas + 300 * gammas) / 400)
    assert (total["woba"], total["teams"]) == (0.235, "Alphas, Gammas")
    split = [r for r in metrics.advanced_lines_by_dates(con, start, end, by_team=True) if r["woba"]]
    assert {r["team_id"]: r["wrc_plus"] for r in split} == {
        "AAA": round(alphas),
        "CCC": round(gammas),
    }


def wpa(con, value, player="batta001", pitcher="pitcp001", teams=("AAA", "CCC"), day=MAY):
    """One play's WPA from the batting team's side. teams: (batting, fielding)."""
    row = {"season": day.year, "game_date": day, "credited_player_id": player}
    row |= {"pitcher_id": pitcher, "batting_team_id": teams[0], "fielding_team_id": teams[1]}
    insert(con, "fct_play_wpa", row | {"win_probability_added": value})


def test_wpa_adds_up_plays_and_reverses_the_sign_for_pitchers(con):
    add_leaders_season(con)
    add_constants(con)
    plays(con, singles=1)
    wpa(con, 0.5)
    wpa(con, -0.124)
    wpa(con, 0.25, teams=("CCC", "BBB"), day=date(2025, 8, 1))
    wpa(con, 0.03, "battb001")  # a pinch-runner: no plate appearance
    end = date(2025, 8, 1)
    for rows in (
        metrics.advanced_season_lines(con, 2025, 2025),
        metrics.advanced_lines_by_dates(con, MAY, end),
    ):
        values = {r["player_id"]: (r["wpa"], r["pitcher_wpa"]) for r in rows}
        assert values == {
            "batta001": (0.63, None),
            "battb001": (0.03, None),
            "pitcp001": (None, -0.66),
        }
    for rows in (
        metrics.advanced_season_lines(con, 2025, 2025, by_team=True),
        metrics.advanced_lines_by_dates(con, MAY, end, by_team=True),
    ):
        mine = {r["team_id"]: r["wpa"] for r in rows if r["player_id"] == "batta001"}
        assert mine == {"AAA": 0.38, "CCC": 0.25}
    [first_day] = [r for r in metrics.advanced_lines_by_dates(con, MAY, MAY) if r["woba"]]
    assert first_day["wpa"] == 0.38


def test_wpa_leaders_have_no_minimum_and_rank_highest_first(con):
    add_leaders_season(con)
    add_constants(con)
    add_game(con, "G1", MAY, "AAA", "CCC", True)
    for player in ("batta001", "battb001"):
        game_batting(con, "G1", MAY, "AAA", player)
    start = {"season": 2025, "game_id": "G1", "team_id": "CCC", "player_id": "pitcp001"}
    insert(con, "fct_pitching_game", start | {"game_date": MAY, "earned_runs": 1})
    plays(con, singles=1)
    wpa(con, 0.1)
    wpa(con, 0.3, "battb001")
    build_season_tables(con)
    for leaders in (
        lambda stat, league: metrics.advanced_leaders(con, 2025, stat, league=league),
        lambda stat, league: metrics.advanced_leaders_by_dates(con, MAY, MAY, stat, league=league),
    ):
        names = [(r["player_name"], r["value"]) for r in leaders("wpa", "MLB")]
        assert names == [("Bo Batter", 0.3), ("Ann Batter", 0.1)]
        assert leaders("wpa", "NL") == []
        [pitcher] = leaders("pitcher_wpa", "NL")
        assert (pitcher["player_name"], pitcher["value"]) == ("Pat Pitcher", -0.4)


def test_rates_without_a_denominator_are_null(con):
    add_leaders_season(con)
    add_constants(con)
    plays(con, walks=1, intentional_walks=1)  # no at-bat, no strikeout, nothing wOBA counts
    [batter] = [r for r in metrics.advanced_lines_by_dates(con, MAY, MAY) if r["plate_appearances"]]
    for stat in ("woba", "wrc_plus", "isolated_power", "babip", "walks_per_strikeout"):
        assert batter[stat] is None, stat
    assert batter["walk_rate"] == 100.0
    [pitcher] = [r for r in metrics.advanced_lines_by_dates(con, MAY, MAY) if r != batter]
    assert (pitcher["fip"], pitcher["pitcher_babip"]) == (None, None)  # no outs recorded


def test_advanced_lines_by_dates_include_both_ends_and_use_the_seasons_constants(con):
    add_leaders_season(con)
    add_constants(con)
    for day, homers in ((1, 9), (2, 1), (3, 1), (4, 9)):
        plays(con, day=date(2025, 5, day), home_runs=homers, out_at_bats=9)
    rows = metrics.advanced_lines_by_dates(con, date(2025, 5, 2), date(2025, 5, 3))
    [batter] = [r for r in rows if r["plate_appearances"]]
    assert (batter["plate_appearances"], batter["woba"]) == (20, 0.2)
    assert batter["wrc_plus"] == round(100 * (-0.1 / 1.25 + 0.12) / 0.12)


def test_dates_across_two_seasons_use_each_seasons_constants(con):
    add_leaders_season(con)
    add_team(con, 2024, "CCC", "Gammas", league="NL")
    add_constants(con)
    add_constants(con, 2024, fip_constant=4.0)
    plays(con, outs=30)
    plays(con, day=date(2024, 5, 1), outs=10)
    [line] = metrics.advanced_lines_by_dates(con, date(2024, 5, 1), MAY)
    assert (line["player_id"], line["fip"]) == ("pitcp001", 3.25)


def test_outs_on_the_bases_count_for_the_pitcher(con):
    """A runner caught stealing is an out with no plate appearance."""
    add_leaders_season(con)
    add_constants(con)
    plays(con, walks=1, outs=2)
    plays(con, outs=1)
    rows = metrics.advanced_lines_by_dates(con, MAY, MAY)
    [pitcher] = [r for r in rows if r["innings_pitched"]]
    assert (pitcher["innings_pitched"], pitcher["fip"]) == ("1.0", 6.0)
    assert len(rows) == 2  # the second row adds no batter of its own


def test_a_season_split_by_team_keeps_each_teams_counts(con):
    add_leaders_season(con)
    add_constants(con)
    lahman_batting(con, 2025, "AAA", 1, "batta001", league="AL", plate_appearances=10)
    lahman_batting(con, 2025, "CCC", 2, "batta001", league="NL", plate_appearances=20)
    lahman_batting(con, 2025, "AAA", 1, "battb001", league="AL", plate_appearances=10)
    plays(con, singles=5, out_at_bats=5)
    plays(con, teams=("CCC", "BBB"), day=date(2025, 8, 1), singles=5, out_at_bats=15)
    build_season_tables(con)
    lines = metrics.advanced_season_lines(con, 2025, 2025, by_team=True)
    mine = [r for r in lines if r["player_id"] == "batta001"]
    assert [(r["teams"], r["woba"], r["plate_appearances"]) for r in mine] == [
        ("Alphas", 0.45, 10),
        ("Gammas", 0.225, 20),
    ]


def test_advanced_leaders_by_dates_qualify_and_rank(con):
    add_leaders_season(con)
    add_constants(con)
    add_game(con, "G1", MAY, "AAA", "CCC", True)
    for player, homers in (("batta001", 1), ("battb001", 2)):
        plays(con, player, home_runs=homers, out_at_bats=3 - homers + (player == "batta001"))
    start = {"season": 2025, "game_id": "G1", "team_id": "CCC", "player_id": "pitcp001"}
    insert(con, "fct_pitching_game", start | {"game_date": MAY, "earned_runs": 1})
    # 3.1 PA per team game rounds to 3: both qualify (4 and 3 PA).
    rows = metrics.advanced_leaders_by_dates(con, MAY, MAY, "woba")
    assert [(r["player_name"], r["value"], r["plate_appearances"]) for r in rows] == [
        ("Bo Batter", 1.333, 3),
        ("Ann Batter", 0.5, 4),
    ]
    assert rows[0]["qualifying_plate_appearances"] == 3
    assert metrics.advanced_leaders_by_dates(con, MAY, MAY, "woba", league="NL") == []
    # One team game needs three outs, and these plays had none.
    assert metrics.advanced_leaders_by_dates(con, MAY, MAY, "pitcher_strikeout_rate") == []
    plays(con, "battb001", strikeouts=3, outs=3)
    [top] = metrics.advanced_leaders_by_dates(con, MAY, MAY, "pitcher_strikeout_rate", league="NL")
    assert (top["player_name"], top["value"], top["earned_run_average"]) == (
        "Pat Pitcher", 30.0, 9.0
    )  # fmt: skip


@pytest.mark.parametrize(
    ("stat", "first"),
    [("strikeout_rate", "Ann Batter"), ("walk_rate", "Bo Batter"), ("babip", "Bo Batter")],
)
def test_only_a_batters_strikeout_rate_ranks_lowest_first(con, stat, first):
    add_leaders_season(con)
    add_constants(con)
    for player, extra in (("batta001", 1), ("battb001", 5)):
        lahman_batting(con, 2025, "AAA", 1, player, league="AL", plate_appearances=600)
        plays(con, player, strikeouts=extra, walks=extra, singles=extra, out_at_bats=20 - extra)
    build_season_tables(con)
    assert metrics.advanced_leaders(con, 2025, stat)[0]["player_name"] == first


def test_league_leaders_count_only_that_leagues_plays(con):
    add_leaders_season(con)
    add_constants(con)
    lahman_batting(con, 2025, "AAA", 1, "batta001", league="AL", plate_appearances=502)
    lahman_batting(con, 2025, "CCC", 2, "batta001", league="NL", plate_appearances=502)
    plays(con, singles=10, out_at_bats=10)
    plays(con, teams=("CCC", "BBB"), out_at_bats=20)
    build_season_tables(con)
    values = {
        league: metrics.advanced_leaders(con, 2025, "woba", league=league)[0]
        for league in ("MLB", "AL", "NL")
    }
    assert {k: r["value"] for k, r in values.items()} == {"MLB": 0.225, "AL": 0.45, "NL": 0.0}
    assert values["AL"]["teams"] == "Alphas"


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
    build_season_tables(con)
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


def test_teams_a_player_joined_in_the_same_place_keep_one_order(con):
    """Regression: his first batting and first pitching team tied, so their order could change."""
    add_leaders_season(con)
    add_constants(con)
    lahman_batting(con, 2025, "BBB", 1, league="AL", plate_appearances=600)
    lahman_pitching(con, 2025, "AAA", 1, "batta001", league="AL")
    plays(con, singles=1, teams=("BBB", "CCC"))
    build_season_tables(con)
    for _ in range(5):
        [line] = [
            r for r in metrics.advanced_season_lines(con, 2025, 2025) if r["woba"] is not None
        ]
        [leader] = metrics.advanced_leaders(con, 2025, "woba")
        assert line["teams"] == leader["teams"] == "Alphas, Betas"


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


def daily_race(con, day):
    """The AL in standings_by_date on one May date, by team."""
    rows = metrics.standings_by_date(con, date(2025, 5, 1), date(2025, 5, day))
    return {
        r["team_id"]: r
        for r in rows
        if r["standings_date"] == date(2025, 5, day) and r["league"] == "AL"
    }


def test_the_last_wild_card_spot_changes_by_date(con):
    # After 10 days EA4 (5-5) is one game out; it wins twice as WE3 (6-4) loses twice.
    add_league(
        con,
        {"EA1": ("East", 10, 0), "EA2": ("East", 8, 2), "WE1": ("West", 9, 1)}
        | {"WE2": ("West", 7, 3), "WE3": ("West", 6, 6), "EA4": ("East", 5, 5)},
    )
    for day in (11, 12):
        add_game(con, f"EA4202505{day}0", date(2025, 5, day), "EA4", "NNN", home_won=True)
    before, after = daily_race(con, 10), daily_race(con, 12)
    held = [{t for t, r in al.items() if r["holds_wild_card"]} for al in (before, after)]
    assert held == [{"EA2", "WE2", "WE3"}, {"EA2", "WE2", "EA4"}]
    assert {r["last_spot_above_500"] for r in before.values()} == {2}
    assert {r["last_spot_above_500"] for r in after.values()} == {2}
    assert before["EA4"]["wild_card_games_behind"] == after["WE3"]["wild_card_games_behind"] == 1
    assert before["EA1"]["wild_card_games_behind"] is None


def test_the_daily_race_ties_the_last_spot_and_counts_tied_leaders(con):
    add_league(
        con,
        {"EA1": ("East", 8, 4), "EA2": ("East", 8, 4), "EA3": ("East", 6, 6)}
        | {"WE1": ("West", 9, 3), "WE2": ("West", 7, 5), "WE3": ("West", 6, 6)}
        | {"WE4": ("West", 2, 10)},
    )
    al = daily_race(con, 12)
    assert {t for t, r in al.items() if r["is_division_leader"]} == {"EA1", "EA2", "WE1"}
    assert {t: r["wild_card_tie"] for t, r in al.items() if r["holds_wild_card"]} == {
        "WE2": False, "EA3": True, "WE3": True
    }  # fmt: skip
    assert al["WE4"]["last_spot_above_500"] == 0


def test_the_last_spot_is_blank_when_tied_leaders_hold_every_wild_card(con):
    teams = {f"EA{n}": ("East", 3, 1) for n in range(1, 5)} | {"EA5": ("East", 1, 3)}
    add_league(con, teams)
    al = daily_race(con, 4)
    assert not any(r["holds_wild_card"] for r in al.values())
    assert {r["last_spot_above_500"] for r in al.values()} == {None}
    assert al["EA5"]["wild_card_games_behind"] is None


def test_standings_refuse_an_unknown_group(con):
    with pytest.raises(ValueError, match="unknown standings group"):
        metrics.standings(con, date(2025, 5, 1), date(2025, 5, 2), group_by="conference")


def pitcher_war(con, value, player="pitcp001", team="CCC", day=MAY):
    """One game's pitcher WAR."""
    row = {"season": day.year, "game_date": day, "team_id": team, "player_id": player}
    insert(con, "fct_pitcher_war_game", row | {"pitcher_war": value})


def test_pitcher_war_adds_up_games_for_a_season_dates_and_each_team(con):
    add_leaders_season(con)
    add_constants(con)
    august = date(2025, 8, 1)
    for team, day, value in (("CCC", MAY, 0.31), ("CCC", MAY, 0.31), ("AAA", august, -0.12)):
        pitcher_war(con, value, team=team, day=day)
        plays(con, teams=("BBB", team), day=day, outs=3)
    for rows in (
        metrics.advanced_season_lines(con, 2025, 2025),
        metrics.advanced_lines_by_dates(con, MAY, august),
    ):
        line = one(rows, player_id="pitcp001")
        assert line["pitcher_war"] == 0.5
    for rows in (
        metrics.advanced_season_lines(con, 2025, 2025, by_team=True),
        metrics.advanced_lines_by_dates(con, MAY, august, by_team=True),
    ):
        mine = {r["team_id"]: r["pitcher_war"] for r in rows if r["player_id"] == "pitcp001"}
        assert mine == {"CCC": 0.6, "AAA": -0.1}
    assert one(metrics.advanced_lines_by_dates(con, MAY, MAY), player_id="pitcp001")[
        "pitcher_war"
    ] == 0.6  # fmt: skip


def test_pitcher_war_leaders_have_no_minimum_and_take_a_league(con):
    add_leaders_season(con)
    add_constants(con)
    add_game(con, "G1", MAY, "AAA", "CCC", True)
    for player, team, value in (("pitcp001", "CCC", 0.24), ("pitcq001", "AAA", -0.04)):
        row = {"season": 2025, "game_id": "G1", "team_id": team, "player_id": player}
        insert(con, "fct_pitching_game", row | {"game_date": MAY, "earned_runs": 1})
        pitcher_war(con, value, player, team)
        plays(con, pitcher=player, teams=("BBB", team), outs=1)
    build_season_tables(con)
    for leaders in (
        lambda league: metrics.advanced_leaders(con, 2025, "pitcher_war", league=league),
        lambda league: metrics.advanced_leaders_by_dates(
            con, MAY, MAY, "pitcher_war", league=league
        ),
    ):
        rows = leaders("MLB")
        assert [(r["player_name"], r["value"]) for r in rows] == [
            ("Pat Pitcher", 0.2),
            ("Quinn Pitcher", 0.0),
        ]
        assert str(rows[1]["value"]) == "0.0"  # never "-0.0"
        assert [r["player_name"] for r in leaders("AL")] == ["Quinn Pitcher"]
        assert [r["player_name"] for r in leaders("NL")] == ["Pat Pitcher"]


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
    game_war(con, "G1", "batta001", batting=4.0)
    plays(con, outs=3)
    add_constants(con)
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
