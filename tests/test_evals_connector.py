"""Tests for asking the golden set through the connector, with a stand-in for Claude Code."""

import json
import sys

import pytest

from saber import cli
from saber.evals import connector, judge, runner
from saber.evals.golden import Question

QUESTION = Question("01_hr", "metric", ("Who led?",), (), ())
FOLLOW_UP = Question("02_two", "follow_up", ("First?", "And then?"), (), ())
TOOLS = ["mcp__saber__guide", "mcp__saber__run_sql"]
INIT = {
    "type": "system",
    "subtype": "init",
    "apiKeySource": "none",
    "mcp_servers": [{"name": "saber", "status": "connected"}],
    "tools": TOOLS,
}


def reply(*blocks):
    partial = {"input_tokens": 1, "output_tokens": 1}  # Claude Code's count so far, not the total
    return {"type": "assistant", "message": {"content": list(blocks), "usage": partial}}


def use(call_id, tool, **arguments):
    return {"type": "tool_use", "id": call_id, "name": f"mcp__saber__{tool}", "input": arguments}


def returned(call_id, text, *, is_error=False):
    content = [{"type": "text", "text": text}]
    block = {"type": "tool_result", "tool_use_id": call_id, "content": content}
    return {"type": "user", "message": {"content": [block | {"is_error": is_error}]}}


def result(text="An answer", **more):
    return {"type": "result", "is_error": False, "result": text} | more


def read(*messages):
    steps, usage = [], dict.fromkeys(connector.USAGE_NAMES.values(), 0)
    return connector.read_turn(iter(messages), steps, usage), steps, usage


def test_a_turn_keeps_the_answer_the_steps_and_the_tokens():
    rows = json.dumps({"rows": [[1]], "row_count": 1})
    text, steps, usage = read(
        INIT,
        reply(use("a", "guide", topic="rules")),
        reply(use("b", "run_sql", query="select 1")),
        returned("a", "The rules"),
        returned("b", rows),
        reply(use("c", "run_sql", query="drop")),
        returned("c", "Only SELECT queries", is_error=True),
        result("Sixty.", usage={"output_tokens": 201, "cache_read_input_tokens": 10}),
    )
    assert text == "Sixty."
    assert [(s.tool, s.ok, s.summary, s.sql) for s in steps] == [
        ("guide", True, "read rules", None),
        ("run_sql", True, "1 row(s)", "select 1"),
        ("run_sql", False, "Only SELECT queries", "drop"),
    ]
    assert usage["output_tokens"] == 201 and usage["cache_read_tokens"] == 10


@pytest.mark.parametrize(
    "messages",
    [
        [INIT | {"apiKeySource": "ANTHROPIC_API_KEY"}, result()],
        [INIT, {"type": "rate_limit_event", "rate_limit_info": {"isUsingOverage": True}}, result()],
        [INIT, result("You've hit your limit", is_error=True)],
    ],
)
def test_asking_pauses_rather_than_spend_money(messages):
    with pytest.raises(judge.JudgePaused):
        read(*messages)


@pytest.mark.parametrize(
    ("messages", "reason"),
    [
        ([INIT | {"mcp_servers": [{"name": "saber", "status": "failed"}]}, result()], "connect"),
        ([INIT | {"mcp_servers": []}, result()], "missing"),
        ([INIT | {"tools": [*TOOLS, "WebSearch"]}, result()], "WebSearch"),
        ([INIT, result("")], "no answer"),
        ([INIT], "stopped before answering"),
    ],
)
def test_an_answer_that_isnt_from_saber_alone_doesnt_count(messages, reason):
    with pytest.raises(judge.AnswerError, match=reason):
        read(*messages)


# A stand-in for `claude`: it answers each turn with what it was sent and what it can see.
FAKE_CLAUDE = f"""
import json, os, sys
keys = [name for name in os.environ if name.startswith("ANTHROPIC_")]
for number, line in enumerate(sys.stdin, start=1):
    said = json.loads(line)["message"]["content"]
    print(json.dumps({INIT!r}), flush=True)
    text = f"{{number}} {{said}} keys={{keys}}"
    print(json.dumps({{"type": "result", "is_error": False, "result": text}}), flush=True)
"""


def test_a_follow_up_is_asked_in_the_same_chat_without_an_api_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(connector, "command", lambda *args: [sys.executable, "-c", FAKE_CLAUDE])
    record = connector.ask_question("some.duckdb", "a-model", FOLLOW_UP)
    assert record["text"] == "2 And then? keys=[]"
    assert set(record) == {"text", "steps", "usage", "seconds"}


def test_a_hung_or_crashed_claude_is_one_failed_answer(monkeypatch):
    monkeypatch.setattr(connector, "TIMEOUT_SECONDS", 0.5)
    script = "import time; time.sleep(60)"
    monkeypatch.setattr(connector, "command", lambda *args: [sys.executable, "-c", script])
    with pytest.raises(judge.AnswerError, match="no answer in"):
        connector.ask_question("some.duckdb", "a-model", QUESTION)
    monkeypatch.setattr(connector, "TIMEOUT_SECONDS", 60)
    script = "import sys; sys.exit('bad option')"
    monkeypatch.setattr(connector, "command", lambda *args: [sys.executable, "-c", script])
    with pytest.raises(judge.AnswerError, match="bad option"):
        connector.ask_question("some.duckdb", "a-model", QUESTION)


def test_claude_gets_only_sabers_server(monkeypatch, tmp_path):
    monkeypatch.setattr(connector, "claude_command", lambda: "claude")
    command = connector.command(tmp_path / "saber.duckdb", "a-model")
    after = {flag: command[command.index(flag) + 1] for flag in command[:-1] if flag[:2] == "--"}
    assert after["--tools"] == after["--setting-sources"] == ""
    assert "--strict-mcp-config" in command and after["--allowedTools"] == "mcp__saber"
    servers = json.loads(after["--mcp-config"])["mcpServers"]
    assert list(servers) == ["saber"]
    assert servers["saber"]["env"]["SABER_DB_PATH"] == str(tmp_path / "saber.duckdb")


@pytest.fixture
def started(monkeypatch, tmp_path):
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(runner, "reference_rows", lambda db_path, question_id: [])
    return runner.new_run("claude-sonnet-5-6", [QUESTION, FOLLOW_UP], 1, connector=True)


def run_it(path, run):
    graded = {"must_have": [], "style": []}
    questions = [QUESTION, FOLLOW_UP]
    return runner.execute(
        path, run, questions, judge=lambda *args: graded, report=lambda line: None
    )


def test_a_connector_run_is_marked_and_reports_what_the_trial_needs(started, monkeypatch):
    path, run = started
    assert "connector" in path.name
    assert run["context"] == connector.connector_version() != runner.context_version()
    steps = [
        {"tool": "guide", "arguments": {"topic": "rules"}},
        {"tool": "run_sql", "arguments": {}},
    ]

    def ask(db_path, model, question):
        used = steps if question is QUESTION else steps[:1]
        return {"text": "Yes", "steps": used, "usage": {}, "seconds": 1.0}

    monkeypatch.setattr(connector, "ask_question", ask)
    assert run_it(path, run) is None
    text = runner.summarize(run, [QUESTION, FOLLOW_UP])
    assert "no API cost" in text and "$" not in text
    assert "in 2 answers: rules 2" in text
    assert "run_sql was used: 01_hr" in text


def test_one_failed_answer_leaves_the_rest_and_can_be_resumed(started, monkeypatch):
    path, run = started

    def ask(db_path, model, question):
        if question is QUESTION:
            raise judge.AnswerError("it crashed")
        return {"text": "Yes", "steps": [], "usage": {}, "seconds": 1.0}

    monkeypatch.setattr(connector, "ask_question", ask)
    assert run_it(path, run) is None
    assert list(run["answers"]) == ["02_two/1"] and runner.unanswered(run) == 1


def test_the_plan_limit_stops_the_run(started, monkeypatch):
    path, run = started

    def ask(*args):
        raise judge.JudgePaused("the Claude plan's usage limit is reached")

    monkeypatch.setattr(connector, "ask_question", ask)
    assert "usage limit" in run_it(path, run)
    assert run["answers"] == {}


def test_eval_connector_sends_nothing_without_yes(monkeypatch, tmp_path, capsys):
    database = tmp_path / "saber.duckdb"
    database.touch()
    monkeypatch.setenv("SABER_DB_PATH", str(database))
    monkeypatch.setattr(runner, "execute", lambda *args: pytest.fail("the run started"))
    assert cli.main(["eval", "--connector", "--only", "01_al_home_runs", "--repeats", "1"]) == 0
    shown = capsys.readouterr().out
    assert "1 answers to ask for, through the connector" in shown and "Nothing was sent" in shown
    assert cli.main(["eval", "--only", "nonsense"]) == 2
