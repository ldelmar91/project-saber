"""What the Ask tab shows besides the reply: each tool call, its SQL, and the cost.

Pure functions, so tests can check them without Streamlit; dashboard.py draws them.
"""

from __future__ import annotations

import json
import os

from saber.agent.loop import Step, Usage

TOOL_LABELS = {
    "seasons": "Checked which seasons are loaded",
    "find_player": "Looked up a player",
    "standings": "Read the standings",
    "leaders": "Read a leaderboard",
    "player_lines": "Read player stat lines",
    "team_lines": "Read team stat lines",
    "player_roles": "Checked player roles",
    "run_sql": "Searched the stats tables",
}


def has_api_key() -> bool:
    """Whether .env (or the environment) sets an Anthropic API key."""
    return bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())


def step_title(number: int, step: Step) -> str:
    """One plain line per tool call, such as "2. Read a leaderboard: 10 row(s)".

    The tool's own name and arguments go in the technical details.
    """
    label = TOOL_LABELS.get(step.tool, step.tool)
    outcome = step.summary if step.ok else f"refused: {step.summary}"
    return f"{number}. {label}: {outcome}"


def rating_line(rating: str, reason: str | None) -> str:
    """What the line under the thumbs says once an answer is rated "up" or "down"."""
    if rating == "up":
        return "Rated helpful. Saved with this chat."
    if reason:
        return "Rated not helpful, with your reason. Saved with this chat."
    return "Rated not helpful. Saved with this chat."


def step_arguments(step: Step) -> str:
    """The tool's arguments as compact JSON, leaving out the SQL, which is shown on its own."""
    shown = {key: value for key, value in step.arguments.items() if key != "query"}
    return json.dumps(shown, ensure_ascii=False) if shown else ""


def usage_line(usage: Usage) -> str:
    """Tokens used by one answer, with how much came from the prompt cache."""
    total_in = usage.input_tokens + usage.cache_read_tokens + usage.cache_write_tokens
    return (
        f"{usage.requests} request(s) · {total_in:,} input tokens "
        f"({usage.cache_read_tokens:,} from cache) · {usage.output_tokens:,} output tokens"
    )
