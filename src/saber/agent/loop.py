"""The agent loop: ask Claude, run the tools it picks, repeat until it answers (design doc 9).

Our own small loop rather than the SDK's tool runner, so every tool call (and its SQL) is
recorded for the app to show, and a question can't use more than MAX_TOOL_CALLS tool calls.

    agent = Agent(db_path)
    history: list = []                      # one per chat; the browser session keeps it
    answer = agent.ask("Who led the AL in home runs?", history)
    answer.text, answer.steps               # the reply, and each tool call with its SQL
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from saber.agent import tools
from saber.agent.prompt import system_prompt

DEFAULT_MODEL = "claude-sonnet-5-6"
DEFAULT_EFFORT = "low"
MAX_TOOL_CALLS = 8
MAX_TOKENS = 16000
# The API's refusal fallback: if this model declines, the same request runs on another model.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MODELS_WITH_FALLBACK = {"claude-sonnet-5-6", "claude-sonnet-5-5", "claude-opus-5-5"}
# Thinking (the model's private reasoning) is tied to the prompt, tools and messages before it.
# Editing context/ changes the prompt, so the API can reject a follow-up in an older chat. The
# request is then sent again with this setting, which drops only the thinking that no longer fits.
THINKING_BETA = "thinking-binding-controls-2026-08-01"
DROP_STALE_THINKING = {
    "type": "adaptive",
    "block_binding": {"prefix_mismatch_behavior": "drop_block"},
}
STALE_THINKING_ERROR = "bound to a different conversation"
BUDGET_NOTE = (
    "You have used this question's tool calls. Answer now from what you have, and say what "
    "you couldn't check."
)


@dataclass
class Step:
    """One tool call: what was asked, whether it worked, and the SQL behind it."""

    tool: str
    arguments: dict[str, Any]
    ok: bool
    summary: str
    sql: str | None = None


@dataclass
class Usage:
    """Tokens a question used, so the cost of an answer can be seen."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    requests: int = 0

    def add(self, usage: Any) -> None:
        self.requests += 1
        self.input_tokens += getattr(usage, "input_tokens", 0) or 0
        self.output_tokens += getattr(usage, "output_tokens", 0) or 0
        self.cache_read_tokens += getattr(usage, "cache_read_input_tokens", 0) or 0
        self.cache_write_tokens += getattr(usage, "cache_creation_input_tokens", 0) or 0


@dataclass
class Answer:
    """The agent's reply to one question."""

    text: str
    steps: list[Step] = field(default_factory=list)
    stop_reason: str | None = None
    usage: Usage = field(default_factory=Usage)


def agent_model() -> str:
    """The model to use: SABER_AGENT_MODEL if set (to compare models in M5), else the default."""
    return os.environ.get("SABER_AGENT_MODEL") or DEFAULT_MODEL


class Agent:
    """Answers questions about the warehouse with the tools in saber.agent.tools."""

    def __init__(
        self,
        db_path: Path | str,
        *,
        client: Any = None,
        model: str | None = None,
        effort: str = DEFAULT_EFFORT,
        max_tool_calls: int = MAX_TOOL_CALLS,
    ) -> None:
        self.db_path = db_path
        if client is None:
            # Imported here, not at the top: the SDK takes seconds to import, and the dashboard
            # imports this module whether or not anyone asks a question.
            import anthropic

            client = anthropic.Anthropic()
        self.client = client
        self.model = model or agent_model()
        self.effort = effort
        self.max_tool_calls = max_tool_calls
        self.system = [
            {"type": "text", "text": system_prompt(), "cache_control": {"type": "ephemeral"}}
        ]
        self.tools = tools.definitions()
        self.drop_stale_thinking = False

    def ask(
        self,
        question: str,
        history: list[dict[str, Any]],
        *,
        before_request: Callable[[], None] | None = None,
    ) -> Answer:
        """Answer one question, adding it and every turn it takes to `history`.

        `before_request` is called before each request to the API. It can raise to stop the
        question there, so no more requests are paid for. If it does, or the API fails
        part-way, `history` is put back as it was, so the chat can go on.
        """
        start = len(history)
        history.append({"role": "user", "content": question})
        answer = Answer(text="")
        try:
            self._run(history, answer, before_request)
        except BaseException:
            del history[start:]
            raise
        return answer

    def _run(
        self,
        history: list[dict[str, Any]],
        answer: Answer,
        before_request: Callable[[], None] | None,
    ) -> None:
        calls = 0
        while True:
            if before_request:
                before_request()
            response = self._respond(history, tools_allowed=calls < self.max_tool_calls)
            answer.usage.add(response.usage)
            answer.stop_reason = response.stop_reason
            history.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "pause_turn":
                continue
            uses = [block for block in response.content if block.type == "tool_use"]
            if response.stop_reason != "tool_use" or not uses:
                answer.text = reply_text(response)
                return

            results = []
            for block in uses:
                if calls >= self.max_tool_calls:
                    results.append(error_result(block.id, BUDGET_NOTE))
                    continue
                calls += 1
                result, step = self._call(block)
                answer.steps.append(step)
                results.append(result)
            if calls >= self.max_tool_calls:
                results.append({"type": "text", "text": BUDGET_NOTE})
            history.append({"role": "user", "content": results})

    def _respond(self, history: list[dict[str, Any]], *, tools_allowed: bool) -> Any:
        """Send the request; if the chat's thinking is out of date, drop it and send once more."""
        try:
            return self._request(history, tools_allowed=tools_allowed)
        except Exception as error:
            if self.drop_stale_thinking or not is_stale_thinking(error):
                raise
        self.drop_stale_thinking = True
        return self._request(history, tools_allowed=tools_allowed)

    def _request(self, history: list[dict[str, Any]], *, tools_allowed: bool) -> Any:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": MAX_TOKENS,
            "system": self.system,
            "tools": self.tools,
            "tool_choice": {"type": "auto" if tools_allowed else "none"},
            "messages": history,
            "output_config": {"effort": self.effort},
            "cache_control": {"type": "ephemeral"},
        }
        betas = []
        if self.model in MODELS_WITH_FALLBACK:
            betas.append(FALLBACK_BETA)
            kwargs["fallbacks"] = "default"
        if self.drop_stale_thinking:
            betas.append(THINKING_BETA)
            kwargs["thinking"] = DROP_STALE_THINKING
        if betas:
            return self.client.beta.messages.create(betas=betas, **kwargs)
        return self.client.messages.create(**kwargs)

    def _call(self, block: Any) -> tuple[dict[str, Any], Step]:
        arguments = dict(block.input) if isinstance(block.input, dict) else {}
        sql = arguments.get("query") if block.name == "run_sql" else None
        try:
            result = tools.call_tool(self.db_path, block.name, arguments)
        except tools.ToolError as error:
            step = Step(block.name, arguments, ok=False, summary=str(error), sql=sql)
            return error_result(block.id, str(error)), step
        except Exception as error:  # a bug or a locked database: tell the agent, keep going
            message = f"The tool failed unexpectedly: {type(error).__name__}: {error}"
            step = Step(block.name, arguments, ok=False, summary=message, sql=sql)
            return error_result(block.id, message), step
        sql = result.get("sql", sql)
        step = Step(block.name, arguments, ok=True, summary=summarize(result), sql=sql)
        content = json.dumps(result, ensure_ascii=False, default=str)
        return {"type": "tool_result", "tool_use_id": block.id, "content": content}, step


def is_stale_thinking(error: Exception) -> bool:
    """Whether the API rejected the chat because the prompt changed after an earlier answer."""
    return getattr(error, "status_code", None) == 400 and STALE_THINKING_ERROR in str(error)


def error_result(tool_use_id: str, message: str) -> dict[str, Any]:
    return {"type": "tool_result", "tool_use_id": tool_use_id, "content": message, "is_error": True}


def summarize(result: dict[str, Any]) -> str:
    """A few words on what a tool returned, for the app's list of steps."""
    if "players" in result:
        return f"{result['matches']} matching player(s)"
    if "seasons" in result:
        return f"latest season {result['latest_season']}"
    count = result.get("row_count", len(result.get("rows", [])))
    return f"{count} row(s)" + (" (more not shown)" if "note" in result else "")


def reply_text(response: Any) -> str:
    """The reply's text; a short explanation when the model stopped without one."""
    text = "\n\n".join(
        block.text for block in response.content if block.type == "text" and block.text
    ).strip()
    if response.stop_reason == "refusal":
        return text or "I can't help with that question."
    if response.stop_reason == "max_tokens":
        return (text + "\n\n_(The answer was cut off because it ran too long.)_").strip()
    return text or "I don't have an answer to that."


def describe_api_error(error: Exception) -> str:
    """A plain explanation of an API failure for the chat, without the request details."""
    import anthropic

    if "Could not resolve authentication method" in str(error):
        return "No Anthropic API key is set. Add ANTHROPIC_API_KEY to .env and restart."
    if isinstance(error, anthropic.AuthenticationError):
        return "The Anthropic API key isn't valid. Check ANTHROPIC_API_KEY in .env."
    if isinstance(error, anthropic.PermissionDeniedError):
        return "The API key isn't allowed to use this model."
    if isinstance(error, anthropic.RateLimitError):
        return "The API is rate-limiting requests. Wait a minute and ask again."
    if isinstance(error, anthropic.BadRequestError):
        message = str(getattr(error, "message", error))
        if "credit balance" in message:
            return "The Anthropic account has no credits left. Add some in the Console."
        return f"The API refused the request: {message}"
    if isinstance(error, anthropic.APIConnectionError):
        return "Couldn't reach the Anthropic API. Check the internet connection."
    if isinstance(error, anthropic.APIStatusError):
        return f"The Anthropic API had a problem ({error.status_code}). Try again shortly."
    return f"Something went wrong: {error}"
