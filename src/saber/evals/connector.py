"""Ask the golden questions through the Claude connector, on the owner's Claude plan (M6 trial).

Each question runs in Claude Code (`claude -p`) with Saber's MCP server as its only tools and a
one-line system prompt, so Claude knows only what the connector tells it. That is as close as a
script gets to asking in a Claude app. Like the judge, it stops rather than spend API money.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import threading
from collections.abc import Iterable, Iterator
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Any

from saber import mcp_server
from saber.agent.loop import DEFAULT_EFFORT, Step, summarize
from saber.agent.prompt import system_prompt
from saber.evals.golden import Question
from saber.evals.judge import (
    AnswerError,
    JudgePaused,
    check_plan_pays,
    claude_command,
    plan_environment,
)

SYSTEM_PROMPT = "You are a helpful assistant."
TIMEOUT_SECONDS = 300
TOOL_PREFIX = "mcp__saber__"
# Claude Code's names for the counts the run keeps, and ours.
USAGE_NAMES = {
    "input_tokens": "input_tokens",
    "output_tokens": "output_tokens",
    "cache_read_input_tokens": "cache_read_tokens",
    "cache_creation_input_tokens": "cache_write_tokens",
}


def connector_version() -> str:
    """A fingerprint of everything the connector tells Claude, so different runs don't mix."""
    shown = [tool.model_dump_json(by_alias=True) for tool in mcp_server.tool_list()]
    parts = [SYSTEM_PROMPT, mcp_server.instructions(), system_prompt(), *shown]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:12]


def command(db_path: Path | str, model: str) -> list[str]:
    """Claude Code with Saber's server and nothing else: no other tools, settings or memory."""
    server = {
        "command": sys.executable,
        "args": ["-m", "saber.cli", "mcp"],
        "env": {"SABER_DB_PATH": str(Path(db_path).resolve())},
    }
    return [
        claude_command(), "-p",
        "--model", model,
        "--effort", DEFAULT_EFFORT,
        "--system-prompt", SYSTEM_PROMPT,
        "--tools", "",
        "--setting-sources", "",
        "--strict-mcp-config",
        "--mcp-config", json.dumps({"mcpServers": {"saber": server}}),
        "--allowedTools", TOOL_PREFIX.removesuffix("__"),
        "--no-session-persistence",
        "--input-format", "stream-json",
        "--output-format", "stream-json", "--verbose",
    ]  # fmt: skip


def ask_question(db_path: Path | str, model: str, question: Question) -> dict[str, Any]:
    """Ask every turn in one chat; the same record as runner.ask_question."""
    started = perf_counter()
    with (
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder,
        tempfile.TemporaryFile("w+", encoding="utf-8") as errors,
        subprocess.Popen(
            command(db_path, model),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=errors,
            env=plan_environment(),
            cwd=folder,
            text=True,
            encoding="utf-8",
        ) as process,
    ):
        timed_out = threading.Event()

        def stop() -> None:
            timed_out.set()
            process.kill()

        timer = threading.Timer(TIMEOUT_SECONDS, stop)
        timer.start()
        try:
            record = converse(process, question.turns)
            process.wait()  # the timer still stops it if it hangs
        except (AnswerError, OSError) as error:
            process.kill()
            process.wait()
            if timed_out.is_set():
                raise AnswerError(f"no answer in {TIMEOUT_SECONDS} seconds") from error
            errors.seek(0)
            raise AnswerError(f"{error} {errors.read().strip()[:300]}".strip()) from error
        except BaseException:
            process.kill()
            raise
        finally:
            timer.cancel()
    return record | {"seconds": round(perf_counter() - started, 1)}


def converse(process: Any, turns: Iterable[str]) -> dict[str, Any]:
    """Send each turn once the one before is answered; keep the last answer and every step."""
    messages = read_messages(process.stdout)
    text, steps, usage = "", [], dict.fromkeys(USAGE_NAMES.values(), 0)
    for turn in turns:
        content = {"role": "user", "content": turn}
        process.stdin.write(json.dumps({"type": "user", "message": content}) + "\n")
        process.stdin.flush()
        text = read_turn(messages, steps, usage)
    process.stdin.close()
    return {"text": text, "steps": [asdict(step) for step in steps], "usage": usage}


def read_messages(lines: Iterable[str]) -> Iterator[dict[str, Any]]:
    """Claude Code's JSON lines, skipping anything that isn't one."""
    for line in lines:
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(message, dict):
            yield message


def read_turn(messages: Iterator[dict[str, Any]], steps: list[Step], usage: dict[str, int]) -> str:
    """Read up to the turn's answer, adding its tool calls to `steps` and tokens to `usage`."""
    calls: dict[str, Step] = {}
    for message in messages:
        check_plan_pays(message)
        if message.get("subtype") == "init":
            check_server(message)
        blocks = (message.get("message") or {}).get("content")
        for block in blocks if isinstance(blocks, list) else []:
            if block.get("type") == "tool_use":
                name, arguments = block["name"].removeprefix(TOOL_PREFIX), block["input"]
                sql = arguments.get("query") if name == "run_sql" else None
                step = Step(name, arguments, ok=False, summary="no result", sql=sql)
                calls[block["id"]] = step
                steps.append(step)
            elif block.get("type") == "tool_result" and block.get("tool_use_id") in calls:
                finish_step(calls[block["tool_use_id"]], block)
        if message.get("type") == "result":  # its counts cover the whole turn; others are partial
            for theirs, ours in USAGE_NAMES.items():
                usage[ours] += (message.get("usage") or {}).get(theirs) or 0
            return read_answer(message)
    raise AnswerError("Claude Code stopped before answering.")


def check_server(message: dict[str, Any]) -> None:
    """An answer without Saber's tools would come from memory, so it must not count."""
    servers = {server["name"]: server["status"] for server in message.get("mcp_servers", [])}
    if servers.get("saber") != "connected":
        raise AnswerError(f"Saber's server didn't connect ({servers.get('saber', 'missing')}).")
    others = [tool for tool in message.get("tools", []) if not tool.startswith(TOOL_PREFIX)]
    if others:
        raise AnswerError(f"Claude had tools besides Saber's: {', '.join(others)}.")


def finish_step(step: Step, block: dict[str, Any]) -> None:
    """Record what a tool call returned, in the same few words as the Ask tab."""
    content = block.get("content")
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content)
    step.ok = not block.get("is_error")
    if not step.ok:
        step.summary = str(content)
    elif step.tool == mcp_server.GUIDE.name:
        step.summary = f"read {step.arguments.get('topic')}"
    else:
        try:
            step.summary = summarize(json.loads(content))
        except (TypeError, ValueError):  # Claude Code replaced a long result with a note
            step.summary = "result not read as JSON"


def read_answer(message: dict[str, Any]) -> str:
    text = str(message.get("result") or "").strip()
    if message.get("is_error") or not text:
        reason = (text or "no answer")[:300]
        if "limit" in reason.lower() or "login" in reason.lower():
            raise JudgePaused(reason)
        raise AnswerError(reason)
    return text
