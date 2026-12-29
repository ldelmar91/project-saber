"""Tests for the agent's prompt and loop, with a fake Claude client: no API calls, no cost.

The fake client returns scripted responses shaped like the SDK's (objects with .type, .text,
.content, .stop_reason, .usage) and records every request, so the tests can check what the loop
sends: the cached system prompt, the tools, the tool results and the tool-call budget.
"""

from types import SimpleNamespace

import pytest

from saber.agent import loop, prompt, tools
from saber.agent.loop import Agent, Step, Usage
from saber.app import chat
from saber.config import REPO_DIR

# --- A fake client ------------------------------------------------------------------------


def text(value):
    return SimpleNamespace(type="text", text=value)


def tool_use(name, arguments, use_id="toolu_1"):
    return SimpleNamespace(type="tool_use", id=use_id, name=name, input=arguments)


def response(*blocks, stop_reason="end_turn"):
    usage = SimpleNamespace(
        input_tokens=100,
        output_tokens=20,
        cache_read_input_tokens=1000,
        cache_creation_input_tokens=0,
    )
    return SimpleNamespace(content=list(blocks), stop_reason=stop_reason, usage=usage)


class FakeMessages:
    def __init__(self, script, requests):
        self.script = script
        self.requests = requests

    def create(self, **kwargs):
        self.requests.append(kwargs | {"messages": list(kwargs["messages"])})
        next_response = self.script.pop(0)
        if isinstance(next_response, Exception):
            raise next_response
        return next_response


class FakeClient:
    """Plays back `script`, one response per request, on both the plain and beta endpoints."""

    def __init__(self, *script):
        self.requests = []
        self.messages = FakeMessages(list(script), self.requests)
        self.beta = SimpleNamespace(messages=self.messages)


@pytest.fixture(autouse=True)
def default_model(monkeypatch):
    """Tests expect the default model, whatever the developer's own environment sets."""
    monkeypatch.delenv("SABER_AGENT_MODEL", raising=False)


@pytest.fixture
def fake_tools(monkeypatch):
    """Replace call_tool with a recorder; a tool named "broken" raises ToolError."""
    called = []

    def fake_call_tool(db_path, name, arguments):
        called.append((name, arguments))
        if name == "broken":
            raise tools.ToolError("That can't be answered.")
        if name == "run_sql":
            return {"columns": ["n"], "rows": [[2430]], "row_count": 1, "sql": arguments["query"]}
        return {"row_count": 3, "rows": [{"player_name": "Cal Raleigh", "home_runs": 60}]}

    monkeypatch.setattr(tools, "call_tool", fake_call_tool)
    return called


def agent(client, **kwargs):
    return Agent("unused.duckdb", client=client, **kwargs)


# --- The system prompt --------------------------------------------------------------------


def test_the_prompt_starts_with_the_agents_instructions_not_the_file_header():
    system = prompt.system_prompt()
    assert system.startswith("You answer questions about Major League Baseball")
    assert "The first part of the chat agent's system prompt" not in system


def test_the_prompt_holds_every_reference_file_word_for_word_in_order():
    system = prompt.system_prompt()
    positions = []
    for name in prompt.REFERENCE_FILES:
        body = (REPO_DIR / "context" / name).read_text(encoding="utf-8").strip()
        assert body in system, name
        positions.append(system.index(body))
    assert positions == sorted(positions)


def test_the_prompt_is_the_same_every_time_so_it_can_be_cached():
    assert prompt.system_prompt() == prompt.system_prompt()


# --- One question -------------------------------------------------------------------------


def test_a_reply_without_tools_is_returned_as_is(fake_tools):
    client = FakeClient(response(text("Hello! Ask me about the 2025 season.")))
    history = []
    answer = agent(client).ask("hi", history)
    assert answer.text == "Hello! Ask me about the 2025 season."
    assert answer.steps == []
    assert [message["role"] for message in history] == ["user", "assistant"]


def test_the_request_caches_the_prompt_and_sends_every_tool(fake_tools):
    client = FakeClient(response(text("ok")))
    agent(client).ask("hi", [])
    request = client.requests[0]
    assert request["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert request["system"][0]["text"] == prompt.system_prompt()
    assert request["cache_control"] == {"type": "ephemeral"}
    assert request["tools"] == tools.definitions()
    assert request["tool_choice"] == {"type": "auto"}
    assert request["output_config"] == {"effort": "low"}
    assert request["model"] == "claude-sonnet-5-6"


def test_sonnet_turns_on_the_refusal_fallback_and_haiku_does_not(fake_tools):
    client = FakeClient(response(text("ok")), response(text("ok")))
    agent(client).ask("hi", [])
    agent(client, model="claude-haiku-5-5").ask("hi", [])
    sonnet, haiku = client.requests
    assert sonnet["betas"] == [loop.FALLBACK_BETA] and sonnet["fallbacks"] == "default"
    assert "fallbacks" not in haiku and "betas" not in haiku


class ApiError(Exception):
    """Stands in for the SDK's status errors."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.status_code = status_code


STALE = "messages.1.content.0: this thinking block is bound to a different conversation"


@pytest.mark.parametrize("model", ["claude-sonnet-5-6", "claude-haiku-5-5"])
def test_a_chat_survives_a_change_to_the_prompt(fake_tools, model):
    client = FakeClient(ApiError(STALE), response(text("ok")))
    history = [{"role": "user", "content": "before"}, {"role": "assistant", "content": "x"}]
    assert agent(client, model=model).ask("hi", history).text == "ok"
    first, second = client.requests
    assert "thinking" not in first
    assert second["thinking"] == loop.DROP_STALE_THINKING
    assert loop.THINKING_BETA in second["betas"]
    assert second["messages"] == first["messages"]
    assert ("fallbacks" in second) == (model in loop.MODELS_WITH_FALLBACK)
    assert [turn["role"] for turn in history] == ["user", "assistant", "user", "assistant"]


@pytest.mark.parametrize(
    "script", [[ApiError("bad tool schema")], [ApiError(STALE, 500)], [ApiError(STALE)] * 2]
)
def test_other_api_errors_are_not_hidden_and_the_retry_happens_once(fake_tools, script):
    client, history = FakeClient(*script), []
    with pytest.raises(ApiError):
        agent(client).ask("hi", history)
    assert len(client.requests) == len(script) and history == []


class Stopped(BaseException):
    """Like Streamlit's own signal for Stop, which `except Exception` doesn't catch."""


def test_a_stopped_question_sends_no_more_requests_and_leaves_the_history(fake_tools):
    # Regression: after Stop the agent went on to its answer, and every request was paid for.
    client = FakeClient(
        response(tool_use("run_sql", {"query": "select 1"}), stop_reason="tool_use"),
        response(text("never sent")),
    )
    before = [{"role": "user", "content": "before"}, {"role": "assistant", "content": "x"}]
    history = list(before)

    def stop_after_the_first_request():
        if client.requests:
            raise Stopped

    with pytest.raises(Stopped):
        agent(client).ask("hi", history, before_request=stop_after_the_first_request)
    assert len(client.requests) == 1
    assert history == before


def test_the_model_can_be_set_in_the_environment(monkeypatch, fake_tools):
    monkeypatch.setenv("SABER_AGENT_MODEL", "claude-haiku-5-5")
    assert agent(FakeClient()).model == "claude-haiku-5-5"


def test_tool_calls_run_and_their_results_go_back(fake_tools):
    client = FakeClient(
        response(
            text("Let me look."),
            tool_use("leaders", {"category": "batting", "stat": "home_runs"}),
            stop_reason="tool_use",
        ),
        response(text("Cal Raleigh led MLB with 60 home runs.")),
    )
    history = []
    answer = agent(client).ask("Who hit the most home runs?", history)
    assert fake_tools == [("leaders", {"category": "batting", "stat": "home_runs"})]
    assert answer.text == "Cal Raleigh led MLB with 60 home runs."
    assert [step.tool for step in answer.steps] == ["leaders"]
    assert answer.steps[0].ok and answer.steps[0].summary == "3 row(s)"
    result = history[2]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == "toolu_1"
    assert '"Cal Raleigh"' in result["content"]
    assert answer.usage.requests == 2 and answer.usage.cache_read_tokens == 2000


def test_the_sql_of_every_run_sql_call_is_kept(fake_tools):
    query = "select count(*) as n from analytics.fct_games"
    client = FakeClient(
        response(tool_use("run_sql", {"query": query}), stop_reason="tool_use"),
        response(text("2,430 games.")),
    )
    answer = agent(client).ask("How many games?", [])
    assert answer.steps[0].sql == query


def test_a_refused_tool_call_goes_back_as_an_error_and_the_loop_goes_on(fake_tools):
    client = FakeClient(
        response(tool_use("broken", {}), stop_reason="tool_use"),
        response(text("Career totals aren't loaded.")),
    )
    history = []
    answer = agent(client).ask("Career WAR?", history)
    assert answer.steps[0].ok is False
    assert answer.steps[0].summary == "That can't be answered."
    assert history[2]["content"][0]["is_error"] is True
    assert answer.text == "Career totals aren't loaded."


def test_parallel_tool_calls_go_back_together(fake_tools):
    client = FakeClient(
        response(
            tool_use("find_player", {"name": "Judge"}, "toolu_a"),
            tool_use("find_player", {"name": "Raleigh"}, "toolu_b"),
            stop_reason="tool_use",
        ),
        response(text("Both found.")),
    )
    history = []
    agent(client).ask("Judge or Raleigh?", history)
    results = history[2]["content"]
    assert [result["tool_use_id"] for result in results] == ["toolu_a", "toolu_b"]


def test_the_tool_call_budget_stops_tools_and_asks_for_an_answer(fake_tools):
    calls = [
        response(tool_use("seasons", {}, f"toolu_{n}"), stop_reason="tool_use") for n in range(3)
    ]
    client = FakeClient(*calls, response(text("Here is what I found.")))
    history = []
    answer = agent(client, max_tool_calls=3).ask("Tell me everything.", history)
    assert len(fake_tools) == 3
    assert [request["tool_choice"] for request in client.requests] == [
        {"type": "auto"},
        {"type": "auto"},
        {"type": "auto"},
        {"type": "none"},
    ]
    assert history[-2]["content"][-1] == {"type": "text", "text": loop.BUDGET_NOTE}
    assert answer.text == "Here is what I found."


def test_calls_past_the_budget_in_one_turn_are_refused_not_run(fake_tools):
    client = FakeClient(
        response(
            tool_use("seasons", {}, "toolu_a"),
            tool_use("seasons", {}, "toolu_b"),
            stop_reason="tool_use",
        ),
        response(text("Done.")),
    )
    history = []
    agent(client, max_tool_calls=1).ask("q", history)
    assert len(fake_tools) == 1
    second = history[2]["content"][1]
    assert second["tool_use_id"] == "toolu_b" and second["is_error"] is True


def test_a_paused_turn_is_continued(fake_tools):
    client = FakeClient(
        response(text("Working..."), stop_reason="pause_turn"), response(text("Done."))
    )
    assert agent(client).ask("q", []).text == "Done."
    assert len(client.requests) == 2


@pytest.mark.parametrize(
    ("stop_reason", "blocks", "expected"),
    [
        ("refusal", [], "I can't help with that question."),
        ("max_tokens", [text("A long answer")], "A long answer\n\n_(The answer was cut off"),
        ("end_turn", [], "I don't have an answer to that."),
    ],
)
def test_a_reply_that_stops_early_says_so(fake_tools, stop_reason, blocks, expected):
    client = FakeClient(response(*blocks, stop_reason=stop_reason))
    assert agent(client).ask("q", []).text.startswith(expected)


def test_an_api_failure_leaves_the_history_as_it_was(fake_tools):
    client = FakeClient(
        response(tool_use("seasons", {}), stop_reason="tool_use"), RuntimeError("network down")
    )
    history = [{"role": "user", "content": "earlier"}, {"role": "assistant", "content": []}]
    with pytest.raises(RuntimeError):
        agent(client).ask("q", history)
    assert len(history) == 2


def test_a_second_question_carries_the_conversation(fake_tools):
    client = FakeClient(response(text("60.")), response(text("He plays for Seattle.")))
    history = []
    bot = agent(client)
    bot.ask("How many home runs did Raleigh hit?", history)
    bot.ask("Which team?", history)
    roles = [message["role"] for message in client.requests[1]["messages"]]
    assert roles == ["user", "assistant", "user"]


def test_an_unknown_api_error_is_described_plainly():
    assert loop.describe_api_error(RuntimeError("boom")) == "Something went wrong: boom"


def test_a_missing_key_is_described_plainly():
    error = TypeError('"Could not resolve authentication method. Expected one of api_key"')
    assert "ANTHROPIC_API_KEY" in loop.describe_api_error(error)


def test_importing_the_loop_does_not_import_the_sdk():
    # The SDK takes seconds to import; the dashboard imports the loop on every first load.
    import subprocess
    import sys

    code = "import sys, saber.agent.loop, saber.app.chat; print('anthropic' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"


# --- What the Ask tab shows ---------------------------------------------------------------


def test_step_titles_say_in_plain_words_what_was_done_and_what_came_back():
    # The review found "Ran its own SQL (run_sql)" too technical; tool names are now in the
    # technical details.
    ok = Step("leaders", {"stat": "home_runs"}, ok=True, summary="10 row(s)")
    refused = Step("run_sql", {"query": "select 1"}, ok=False, summary="Only SELECT")
    assert chat.step_title(1, ok) == "1. Read a leaderboard: 10 row(s)"
    assert chat.step_title(2, refused) == "2. Searched the stats tables: refused: Only SELECT"
    assert chat.step_arguments(ok) == '{"stat": "home_runs"}'
    assert chat.step_arguments(refused) == ""  # the SQL is shown on its own


def test_usage_line_counts_cached_tokens_as_input():
    usage = Usage(input_tokens=500, output_tokens=80, cache_read_tokens=18000, requests=2)
    assert chat.usage_line(usage) == (
        "2 request(s) · 18,500 input tokens (18,000 from cache) · 80 output tokens"
    )
