"""What the Ask tab shows besides the reply: each tool call, its SQL, and the cost.

Also writes rated answers as Markdown for `saber ratings`. Pure functions, so tests can check
them without Streamlit; dashboard.py and cli.py show them.
"""

from __future__ import annotations

import json
import os
from typing import Any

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


RATING_NAMES = {"down": "not helpful", "up": "helpful"}  # in the order `saber ratings` lists them


def ratings_report(
    ratings: list[dict[str, Any]], *, only: str | None = None, limit: int = 20
) -> str:
    """Rated answers (from history.list_ratings) as Markdown: not helpful first, then helpful.

    `only` is the rating they were filtered to, if any, so the count can say so.
    """
    counts = {name: sum(r["rating"] == name for r in ratings) for name in RATING_NAMES}
    answers = f"{len(ratings)} rated answer{'' if len(ratings) == 1 else 's'}"
    if only:
        count = f"{answers}, all {RATING_NAMES[only]}."
    else:
        count = f"{answers}: {counts['up']} helpful, {counts['down']} not helpful."
    ordered = [r for name in RATING_NAMES for r in ratings if r["rating"] == name]
    parts = [count, *(rating_entry(n, r) for n, r in enumerate(ordered[:limit], start=1))]
    if (left_out := len(ordered) - limit) > 0:
        parts.append(f"{left_out} more not shown. Raise --limit to see them.")
    return "\n\n".join(parts)


def rating_entry(number: int, rating: dict[str, Any]) -> str:
    """One rated answer: why it was rated so, the conversation, and the steps behind it."""
    turn = rating["turn"]
    deleted = " (chat deleted)" if rating["deleted"] else ""
    name = RATING_NAMES[rating["rating"]].capitalize()
    lines = [f"## {number}. {name}, {rating['rated_at']:%Y-%m-%d}{deleted}"]
    if rating["rating"] == "down":  # a kept reason says what was wrong, so not for "helpful"
        reason = " ".join((rating["reason"] or "").split())
        lines.append(f"**Reason:** {reason}" if reason else "No reason given")
    if rating["earlier"]:
        lines.append("**Earlier questions in this chat:**")
        lines.append("\n".join(f"- {' '.join(question.split())}" for question in rating["earlier"]))
    lines += [f"**Question:** {turn['question']}", "**Answer:**"]
    lines.append("\n".join(f"> {line}".rstrip() for line in turn["text"].splitlines()))
    lines.append("**Steps:**" if turn["steps"] else "**Steps:** none, no data was looked up")
    for step_number, step in enumerate(turn["steps"], start=1):
        lines.append(step_title(step_number, step))
        if arguments := step_arguments(step):
            lines.append(f"Arguments: `{arguments}`")
        if step.sql:
            lines.append(f"```sql\n{step.sql}\n```")
    lines.append(f"Model: {turn.get('model') or 'unknown'} · Chat: {rating['chat_id']}")
    return "\n\n".join(lines)


def is_phone(user_agent: str | None) -> bool:
    """Whether a browser says it is on a phone. Browsers on phones put "Mobi" in their name."""
    return "Mobi" in (user_agent or "")
