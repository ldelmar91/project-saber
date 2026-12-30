"""Tests for the Claude connector: what an app is told, and what each tool call returns.

They connect the SDK's own client to the server in memory, so no process, port or API is used.
"""

import json

import anyio
import pytest
from mcp import Client
from test_agent_tools import db_path  # noqa: F401  (a fixture: the small hand-made warehouse)

from saber import cli, mcp_server
from saber.agent import prompt, tools

# Claude Code keeps about this much of a connector's instructions (checked Dec 29, 2026).
INSTRUCTIONS_LIMIT = 4_096


def ask(database, *calls):
    """Connect as an app would, make each (name, arguments) call, and return the results."""

    async def run():
        async with Client(mcp_server.build_server(database)) as client:
            return [await client.call_tool(name, arguments) for name, arguments in calls]

    return anyio.run(run)


def text_of(result):
    assert len(result.content) == 1
    return result.content[0].text


def test_the_app_gets_the_instructions_and_every_tool(tmp_path):
    async def run():
        async with Client(mcp_server.build_server(tmp_path / "none.duckdb")) as client:
            return client.instructions, (await client.list_tools()).tools

    instructions, listed = anyio.run(run)
    assert instructions == mcp_server.instructions()
    assert [tool.name for tool in listed] == ["guide", *(tool.name for tool in tools.TOOLS)]
    for shown, tool in zip(listed[1:], tools.TOOLS, strict=True):
        assert shown.description == tool.description
        assert shown.input_schema == tool.input_schema
    assert all(tool.annotations.read_only_hint for tool in listed)


def test_instructions_fit_and_name_only_real_tools_and_topics():
    text = mcp_server.instructions()
    assert "Status:" not in text, "only the part written to the model"
    assert len(text) <= INSTRUCTIONS_LIMIT
    for name in ("guide", "seasons", "find_player", "run_sql", *mcp_server.TOPICS):
        assert f"`{name}`" in text


def test_guide_topics_are_the_whole_system_prompt():
    parts = {topic: mcp_server.read_guide(topic) for topic in mcp_server.TOPICS}
    assert parts["rules"] == prompt.agent_instructions()
    system = prompt.system_prompt()
    for topic, text in parts.items():
        assert text in system, topic
        assert topic in mcp_server.GUIDE.description
        assert len(text) < 50_000, f"{topic} is too long for one tool result"


def test_a_tool_call_returns_what_the_agent_would_get(db_path):  # noqa: F811
    found, rules = ask(db_path, ("find_player", {"name": "ramirez"}), ("guide", {"topic": "rules"}))
    assert not found.is_error
    assert json.loads(text_of(found)) == tools.call_tool(
        db_path, "find_player", {"name": "ramirez"}
    )
    assert "José Ramírez" in text_of(found)
    assert text_of(rules) == prompt.agent_instructions()


@pytest.mark.parametrize(
    ("name", "arguments", "message"),
    [
        ("guide", {"topic": "../.env"}, "topic must be one of"),
        ("guide", {}, "topic must be one of"),
        ("no_such_tool", {}, "no tool called"),
        ("run_sql", {"query": "select * from raw.lahman_people"}, "Only analytics tables"),
        ("run_sql", {"query": "drop table analytics.fct_games"}, "Only SELECT"),
        ("run_sql", {"query": "select * from read_csv('.env')"}, "Table functions"),
        ("leaders", {"category": "batting", "stat": "wins"}, "not a batting leader stat"),
    ],
)
def test_a_bad_call_is_an_error_the_model_can_read(db_path, name, arguments, message):  # noqa: F811
    (result,) = ask(db_path, (name, arguments))
    assert result.is_error
    assert message in text_of(result)


def test_an_unexpected_failure_is_reported_and_the_server_keeps_going(tmp_path):
    failed, guide = ask(
        tmp_path / "missing.duckdb", ("seasons", {}), ("guide", {"topic": "examples"})
    )
    assert failed.is_error and "failed unexpectedly" in text_of(failed)
    assert not guide.is_error


def test_saber_mcp_without_a_database_prints_only_to_stderr(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SABER_DB_PATH", str(tmp_path / "missing.duckdb"))
    assert cli.main(["mcp"]) == 1
    printed = capsys.readouterr()
    assert printed.out == ""
    assert "saber load" in printed.err
