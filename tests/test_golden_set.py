"""Tests that keep the golden set (evals/) well formed, and its reference SQL right.

A wrong reference would mark good answers wrong, so where a tested metric covers the same
question, the two must agree.
"""

import re
import tomllib
from datetime import date

import pytest

from saber import metrics
from saber.agent.sql_guard import connect_readonly, run_sql
from saber.config import REPO_DIR, SEASON, get_settings

EVALS_DIR = REPO_DIR / "evals"
KINDS = {"metric", "sql", "two_sources", "follow_up", "same_name", "decline", "trap"}


def questions() -> list[dict]:
    return tomllib.loads((EVALS_DIR / "golden.toml").read_text(encoding="utf-8"))["question"]


def reference_sql(question_id: str) -> str:
    return (EVALS_DIR / "sql" / f"{question_id}.sql").read_text(encoding="utf-8")


def plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def test_eighteen_questions_with_three_traps():
    kinds = [q["kind"] for q in questions()]
    assert len(kinds) == 18
    assert kinds.count("trap") == 3
    assert set(kinds) == KINDS


def test_every_question_is_complete_and_can_be_scored():
    for question in questions():
        assert set(question) == {"id", "kind", "turns", "facts", "must_have"}, question["id"]
        assert question["turns"] and all(question["turns"]), question["id"]
        assert question["facts"] or question["must_have"], question["id"]


def test_questions_and_reference_files_match_one_to_one():
    ids = [q["id"] for q in questions()]
    assert len(ids) == len(set(ids))
    assert set(ids) == {path.stem for path in (EVALS_DIR / "sql").glob("*.sql")}


def test_no_golden_question_is_a_worked_example():
    text = (REPO_DIR / "context" / "examples.md").read_text(encoding="utf-8")
    examples = {plain(q) for q in re.findall(r"\*\*Question:\*\* (.+)", text)}
    assert len(examples) >= 10
    asked = {plain(turn) for q in questions() for turn in q["turns"]}
    assert not asked & examples


@pytest.fixture(scope="module")
def con():
    db_path = get_settings().db_path
    if not db_path.exists():
        pytest.skip(f"{db_path} does not exist; run `uv run saber load` first")
    with connect_readonly(db_path) as connection:
        yield connection


def reference(con, question_id: str) -> list[dict]:
    """The reference rows, run through the agent's own SQL guard."""
    result = run_sql(con, reference_sql(question_id))
    return [dict(zip(result.columns, row, strict=True)) for row in result.rows]


@pytest.mark.data
def test_every_reference_runs_and_has_its_fact_columns(con):
    for question in questions():
        rows = reference(con, question["id"])
        assert rows, question["id"]
        for column in question["facts"]:
            assert all(row[column] is not None for row in rows), (question["id"], column)


def leaders(rows: list[dict], value: str = "value") -> set[tuple]:
    return {(r["player_name"], float(r[value])) for r in rows if r.get("rank", 1) == 1}


@pytest.mark.data
def test_leader_references_agree_with_the_metrics(con):
    august = (date(SEASON, 8, 1), date(SEASON, 8, 31))
    cases = [
        (
            "01_al_home_runs",
            "home_runs",
            metrics.batting_leaders(con, SEASON, "home_runs", league="AL"),
        ),
        (
            "12_al_steals",
            "stolen_bases",
            metrics.batting_leaders(con, SEASON, "stolen_bases", league="AL"),
        ),
        (
            "03_august_era",
            "earned_run_average",
            metrics.pitching_leaders_by_dates(con, *august, "earned_run_average"),
        ),
        ("05_pitching_war", "pitcher_war", metrics.advanced_leaders(con, SEASON, "pitcher_war")),
    ]
    for question_id, column, metric_rows in cases:
        expected = leaders(metric_rows)
        assert expected and leaders(reference(con, question_id), column) == expected, question_id


@pytest.mark.data
def test_line_references_agree_with_the_metrics(con):
    columns = ("home_runs", "batting_average", "on_base_percentage", "slugging_percentage")
    [soto] = reference(con, "04_soto_june")
    june = metrics.batting_lines_by_dates(con, date(SEASON, 6, 1), date(SEASON, 6, 30))
    [line] = [r for r in june if r["player_id"] == "sotoj001" and r["team_id"] is None]
    assert [float(soto[c]) for c in columns] == [float(line[c]) for c in columns]

    devers = {r["team_name"]: r for r in reference(con, "06_devers_by_team")}
    lines = {
        r["teams"]: r
        for r in metrics.batting_season_lines(con, SEASON, SEASON, by_team=True)
        if r["player_id"] == "dever001" and r["team_id"] is not None
    }
    assert set(devers) == set(lines) and len(devers) == 2
    for team, row in devers.items():
        assert [float(row[c]) for c in columns] == [float(lines[team][c]) for c in columns]


@pytest.mark.data
def test_nl_west_reference_agrees_with_the_standings(con):
    standings = [
        (r["team_name"], r["wins"], r["losses"])
        for r in metrics.standings(con, *metrics.season_dates(con, SEASON))
        if r["league"] == "NL" and r["division"] == "West"
    ]
    rows = reference(con, "02_nl_west_finish")
    assert [(r["team_name"], r["wins"], r["losses"]) for r in rows] == standings


@pytest.mark.data
def test_the_first_two_traps_still_mislead(con):
    """If the obvious query gave the careful answer, the question would no longer be a trap."""
    spin = reference(con, "16_trap_spin_drop")
    obvious = {r["player_name"] for r in spin if r["overall_rank"] == 1}
    careful = {r["player_name"] for r in spin if r["same_pitch_rank"] == 1}
    assert obvious and careful and not obvious & careful

    no_minimum = reference_sql("17_trap_curveball_contact").replace(">= 25", ">= 1")
    assert no_minimum != reference_sql("17_trap_curveball_contact")
    leader = run_sql(con, no_minimum).rows[0][0]
    assert leader != reference(con, "17_trap_curveball_contact")[0]["player_name"]


@pytest.mark.data
def test_two_readings_of_the_third_trap_name_different_batters(con):
    rows = reference(con, "18_trap_high_fastballs")
    by_whiffs = {r["player_name"] for r in rows if r["whiff_rank"] == 1}
    by_xwoba = {r["player_name"] for r in rows if r["xwoba_rank"] == 1}
    assert by_whiffs and by_xwoba and not by_whiffs & by_xwoba
