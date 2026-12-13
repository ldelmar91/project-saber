"""PreToolUse hook for the /tutor skill: blocks anything that could change the project.

Claude Code runs this before every tool call once /tutor is invoked, passing the call as JSON
on stdin. Exit code 0 means "no objection" (normal permission prompts still apply); exit code 2
blocks the call. It is an allowlist: a tool or command that is not listed here is blocked.
Standard library only, so it works without the project's virtual environment.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
NOTES = ROOT / "tutor-notes"

# Tools that cannot change files or send anything anywhere.
SAFE_TOOLS = {
    "AskUserQuestion",
    "SubagentHandback",
    "ToolSearch",
    "WebFetch",
    "WebSearch",
    "mcp__ccd_session__mark_chapter",
    "mcp__ccd_turn__update_plan",
    "mcp__ccd_turn__wrap_up",
    "mcp__ccd_view__show_pane",
    "mcp__visualize__read_me",
    "mcp__visualize__show_widget",
}

# Letters, digits and a little punctuation: no pipes, redirects, quotes, variables or newlines.
PLAIN_COMMAND = re.compile(r"[A-Za-z0-9_./:=@^~, -]+")
QUERY_COMMAND = re.compile(
    r"uv run --no-sync python \.claude/skills/tutor/query\.py (tutor-notes/[A-Za-z0-9_./-]+\.sql)"
)
EXACT_COMMANDS = {
    "uv run --no-sync saber status",
    "uv run --no-sync saber --help",
    "git branch",
    "git branch -a",
    "git branch -vv",
    "git branch --show-current",
}
# Subcommands that only read, whatever positional arguments they get.
READ_ONLY = {
    ("git", "log"),
    ("git", "show"),
    ("git", "diff"),
    ("git", "status"),
    ("git", "blame"),
    ("git", "ls-files"),
    ("gh", "pr", "list"),
    ("gh", "pr", "view"),
    ("gh", "pr", "diff"),
}
# Flags are allowlisted too: `git diff --output=FILE`, for example, writes a file.
SAFE_FLAG = re.compile(
    r"-\d+|-p|-n|-s|-L\d+,\d+|--|--all|--cached|--comments|--follow|--graph|--name-only"
    r"|--name-status|--no-patch|--oneline|--short|--staged|--stat|--state=(open|closed|merged|all)"
)
SAFE_GLOB = re.compile(r"[\w*/.-]*\.(md|py|sql|toml)")


def resolve(path: str) -> Path:
    """Absolute path with `..` and links resolved; relative paths start at the repo root."""
    return Path(os.path.normcase((ROOT / path).resolve()))


def is_under(path: Path, folder: Path) -> bool:
    return path.is_relative_to(os.path.normcase(folder.resolve()))


def is_private(path: str) -> bool:
    """Secrets, raw MLB data and database files (hard rules 2 and 3 in CLAUDE.md)."""
    p = resolve(path)
    is_env = p.name.startswith(".env") and p.name != ".env.example"
    return is_env or ".duckdb" in p.name or is_under(p, ROOT / "data")


def check_command(command: str) -> str | None:
    """Reason to block a shell command, or None if it is on the read-only list."""
    refusal = (
        "only these shell commands are allowed, one at a time with no pipes, quotes or "
        "redirects: git log/show/diff/status/blame/ls-files/branch, gh pr list/view/diff, "
        "`uv run --no-sync saber status`, and the query.py command in SKILL.md."
    )
    if command in EXACT_COMMANDS:
        return None
    if match := QUERY_COMMAND.fullmatch(command):
        return None if is_under(resolve(match[1]), NOTES) else refusal
    if not PLAIN_COMMAND.fullmatch(command):
        return refusal
    words = command.split()
    size = 3 if words[:1] == ["gh"] else 2
    if tuple(words[:size]) not in READ_ONLY:
        return refusal
    for word in words[size:]:
        if word.startswith("-"):
            if not SAFE_FLAG.fullmatch(word):
                return f"the flag {word} is not on the read-only list."
        elif not is_under(resolve(word), ROOT) or is_private(word.split(":")[-1]):
            return f"{word} is outside the project or holds private data."
    return None


def check(tool: str, args: dict) -> str | None:
    """Reason to block this tool call, or None to let it through."""
    if tool in SAFE_TOOLS:
        return None
    if tool in {"Write", "Edit"}:
        path = resolve(args["file_path"])
        if is_under(path, NOTES) and path.suffix in {".md", ".sql"}:
            return None
        return "the tutor can only write .md and .sql files inside tutor-notes/."
    if tool == "Read":
        return "that file is private data." if is_private(args["file_path"]) else None
    if tool in {"Glob", "Grep"}:
        if is_private(args.get("path") or "."):
            return "that folder is private data."
        # An explicit glob makes Grep search gitignored files, so .env and data/ would show up.
        glob = args.get("glob")
        if tool == "Grep" and glob and not SAFE_GLOB.fullmatch(glob):
            return "Grep's glob must end in .md, .py, .sql or .toml."
        return None
    if tool in {"Bash", "PowerShell"}:
        return check_command(args["command"].strip())
    if tool == "Agent" and args.get("subagent_type") == "web-fetch":
        return None
    return f"{tool} is not on the tutor's read-only tool list."


def main() -> int:
    try:
        call = json.load(sys.stdin)
        reason = check(call["tool_name"], call["tool_input"])
    except Exception as exc:  # fail closed: an unexpected input must never slip through
        reason = f"the guard could not check this call ({type(exc).__name__}: {exc})."
    if reason is None:
        return 0
    print(
        f"Tutor mode: {reason} Do not look for a workaround. If the change matters, put it in a "
        "proposal under tutor-notes/.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
