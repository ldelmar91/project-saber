"""Tests for the golden-set eval, with a fake agent and judge: no API calls, no plan usage."""

import json
import os
from types import SimpleNamespace

import pytest

from saber import cli
from saber.agent.loop import Answer, Usage
from saber.evals import golden, judge, runner
from saber.evals.golden import Question, missing_facts, states

QUESTION = Question("01_hr", "metric", ("Who led?",), ("player_name", "home_runs"), ("Is clear.",))
TRAP = Question("02_trap", "trap", ("First?", "And then?"), (), ("States a minimum.",))
ROWS = [{"player_name": "José Ramírez", "home_runs": 60}]

# --- Facts --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("answer", "column", "value", "expected"),
    [
        ("**Jose Ramirez** hit 60.", "player_name", "José Ramírez", True),
        ("The Red Sox went 89-73", "team_name", "Boston Red Sox", True),
        ("The White Sox went 60-102", "team_name", "Boston Red Sox", False),
        ("a 93-69 record", "wins", 93, True),
        ("a 93-69 record", "losses", 69, True),
        ("He hit 160", "home_runs", 60, False),
        ("He hit 60.", "home_runs", 60, True),
        ("a .601 average", "home_runs", 60, False),
        ("They hit nine", "grand_slams", 9, True),
        ("He batted .322", "batting_average", 0.322, True),
        ("He batted 0.322", "batting_average", 0.322, True),
        ("He batted .32", "batting_average", 0.322, False),
        ("a .500 record", "winning_percentage", 0.5, True),
        ("an ERA of 1.01", "earned_run_average", 1.01, True),
        ("an ERA of 11.01", "earned_run_average", 1.01, False),
    ],
)
def test_states_finds_a_fact_however_it_is_written(answer, column, value, expected):
    assert states(golden.plain_text(answer), column, value) is expected


def test_missing_facts_checks_every_tied_row():
    rows = [*ROWS, {"player_name": "Cal Raleigh", "home_runs": 60}]
    assert missing_facts(QUESTION, rows, "José Ramírez hit 60") == ["player_name: Cal Raleigh"]


# --- The judge ----------------------------------------------------------------------------


def grades(count, *, passed=True):
    return {"checks": [{"reason": "Because.", "pass": passed}] * count}


def test_the_plan_judge_never_sees_an_api_key(monkeypatch):
    """`claude -p` bills the API whenever it finds a key (design doc §10)."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-token")
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "1")
    monkeypatch.setattr(judge, "claude_command", lambda: "claude")
    seen = {}

    def fake_run(command, **kwargs):
        seen.update(kwargs, command=command)
        return SimpleNamespace(stdout=stream(), stderr="")

    monkeypatch.setattr(judge.subprocess, "run", fake_run)
    assert judge.ask_plan("Grade this") == grades(1)
    assert not [n for n in seen["env"] if n.upper().startswith(("ANTHROPIC_", "CLAUDE"))]
    assert "PATH" in {name.upper() for name in seen["env"]}
    assert os.path.realpath(seen["cwd"]) != os.path.realpath(os.getcwd())
    assert seen["command"][seen["command"].index("--tools") + 1] == ""


def stream(*, key="none", limit=None, **result):
    messages = [{"type": "system", "subtype": "init", "apiKeySource": key}]
    if limit:
        messages.append({"type": "rate_limit_event", "rate_limit_info": limit})
    messages.append({"type": "result", "is_error": False, "structured_output": grades(1)} | result)
    return "\n".join(json.dumps(message) for message in messages)


@pytest.mark.parametrize(
    "output",
    [
        stream(key="ANTHROPIC_API_KEY"),
        stream(limit={"status": "rejected"}),
        stream(limit={"status": "allowed", "isUsingOverage": True}),
        stream(is_error=True, result="You've hit your limit"),
    ],
)
def test_judging_pauses_rather_than_spend_money(output):
    with pytest.raises(judge.JudgePaused):
        judge.read_reply(output)


def test_a_reply_without_grades_is_an_error_not_a_pass():
    for output in ("", stream(structured_output=None), stream(is_error=True, result="Crashed")):
        with pytest.raises(judge.JudgeError) as error:
            judge.read_reply(output)
        assert not isinstance(error.value, judge.JudgePaused)


def test_judge_answer_splits_must_haves_from_style():
    prompts = []

    def ask(prompt):
        prompts.append(prompt)
        return grades(1 + len(judge.STYLE_CHECKS))

    graded = judge.judge_answer(QUESTION, ROWS, "José Ramírez, 60", ask)
    assert [g["check"] for g in graded["must_have"]] == ["Is clear."]
    assert [g["check"] for g in graded["style"]] == list(judge.STYLE_CHECKS)
    assert "Who led?" in prompts[0] and "José Ramírez" in prompts[0]


def test_judge_answer_rejects_the_wrong_number_of_grades():
    with pytest.raises(judge.JudgeError):
        judge.judge_answer(QUESTION, ROWS, "An answer", lambda prompt: grades(1))


def test_the_judge_uses_the_plan_unless_told_otherwise(monkeypatch):
    monkeypatch.delenv("SABER_JUDGE", raising=False)
    assert judge.default_judge() is judge.ask_plan
    monkeypatch.setenv("SABER_JUDGE", "api")
    assert judge.default_judge() is judge.ask_api
    monkeypatch.setenv("SABER_JUDGE", "other")
    with pytest.raises(judge.JudgeError):
        judge.default_judge()


def test_the_api_judge_reads_json():
    block = SimpleNamespace(type="text", text=json.dumps(grades(2)))
    create = lambda **kwargs: SimpleNamespace(content=[block])  # noqa: E731
    client = SimpleNamespace(messages=SimpleNamespace(create=create))
    assert judge.ask_api("Grade this", client) == grades(2)


# --- The run ------------------------------------------------------------------------------


class FakeAgent:
    asked: list[str] = []

    def ask(self, question, history):
        history.append(question)
        FakeAgent.asked.append(question)
        return Answer("José Ramírez hit 60.", usage=Usage(input_tokens=1_000_000, requests=1))


def fake_judge(question, rows, answer):
    return {
        "must_have": [{"check": "c", "reason": "r", "pass": question.kind != "trap"}],
        "style": [{"check": "s", "reason": "r", "pass": True}],
    }


@pytest.fixture
def started(monkeypatch, tmp_path):
    """A two-question run that saves under tmp_path and needs no database."""
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(runner, "reference_rows", lambda db_path, question_id: ROWS)
    FakeAgent.asked = []
    path, run = runner.new_run("claude-sonnet-5-5", [QUESTION, TRAP])
    assert path.parent == tmp_path / "evals"
    return path, run


def execute(path, run, judge_with=fake_judge):
    return runner.execute(
        path, run, [QUESTION, TRAP], make_agent=FakeAgent, judge=judge_with, report=lambda _: None
    )


def test_a_run_asks_each_question_three_times_and_scores_it(started):
    path, run = started
    assert execute(path, run) is None
    assert FakeAgent.asked.count("Who led?") == 3
    assert FakeAgent.asked.count("First?") == FakeAgent.asked.count("And then?") == 3
    assert runner.load_run(path) == run
    text = runner.summarize(run, [QUESTION, TRAP])
    assert "Passed 1 of 2 questions" in text and "Traps passed: 0 of 1" in text
    assert "Style checks met: 100%" in text
    assert runner.cost(run) == pytest.approx(18.0)  # 9 requests of a million tokens at $2


def test_a_paused_run_resumes_without_asking_the_agent_again(started):
    path, run = started

    def paused(*args):
        raise judge.JudgePaused("the Claude plan's usage limit is reached")

    assert "limit" in execute(path, run, paused)
    saved = runner.load_run(path)
    answered = len(saved["answers"])
    assert answered >= 1 and runner.unanswered(saved) == 6 - answered
    assert not any("grades" in record for record in saved["answers"].values())

    FakeAgent.asked = []
    assert execute(path, saved) is None
    assert runner.unanswered(saved) == 0
    turns = sum(1 for q in FakeAgent.asked if q in ("Who led?", "First?"))
    assert turns == 6 - answered


def test_an_api_failure_stops_the_run(started):
    path, run = started

    class Broken:
        def ask(self, question, history):
            raise RuntimeError("no credits")

    stopped = runner.execute(path, run, [QUESTION, TRAP], make_agent=Broken, judge=fake_judge)
    assert "no credits" in stopped and run["answers"] == {}


def test_two_of_three_right_passes_and_one_does_not(started):
    path, run = started
    execute(path, run)
    run["answers"]["01_hr/1"]["missing_facts"] = ["home_runs: 60"]
    assert "Passed 1 of 2" in runner.summarize(run, [QUESTION, TRAP])
    run["answers"]["01_hr/2"]["missing_facts"] = ["home_runs: 60"]
    assert "Passed 0 of 2" in runner.summarize(run, [QUESTION, TRAP])


def test_the_owner_grades_one_answer_per_question_blind(started, monkeypatch, capsys):
    path, run = started
    execute(path, run)
    monkeypatch.setattr(golden, "reference_rows", lambda db_path, question_id: ROWS)
    replies = iter(["y", "y"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(replies))
    assert cli._grade(path, run, [QUESTION, TRAP]) == 0
    shown = capsys.readouterr().out
    assert "agree on 1 of 2" in shown and "Different: 02_trap/1" in shown
    assert "Because" not in shown and runner.ungraded_by_owner(run) == []


def test_eval_spends_nothing_without_yes(monkeypatch, tmp_path, capsys):
    database = tmp_path / "saber.duckdb"
    database.touch()
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SABER_DB_PATH", str(database))
    monkeypatch.setattr(runner, "execute", lambda *args: pytest.fail("the run started"))
    assert cli.main(["eval"]) == 0
    assert "Nothing was sent" in capsys.readouterr().out
    assert cli.main(["eval", "--kind", "nonsense"]) == 2
