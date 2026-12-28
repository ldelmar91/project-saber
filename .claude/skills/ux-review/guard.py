"""PreToolUse hook for /ux-review: keeps the UX panel read-only (guardrails 4 to 6).

Claude Code runs this before every tool call of the /ux-review skill and of the ux-explorer and
ux-panelist subagents, passing the call as JSON on stdin. Exit code 0 means "no objection" (normal
permission prompts still apply); exit code 2 blocks the call. It is an allowlist: a tool that is
not listed here is blocked. Standard library only, so it runs without the project's environment.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[3]
REVIEWS = ROOT / "ux-reviews"
DASHBOARD_PORT = 8517
DASHBOARD_SERVER = "ux-review-dashboard"
SUBAGENTS = {"ux-explorer", "ux-panelist"}

# What the panel may read: its own instructions, the decision logs, the app code (guardrail 5)
# and the stat glossary. Top-level .md files (PROGRESS.md, the brief) are allowed separately.
READABLE = [
    ROOT / ".claude" / "ux-panel",
    ROOT / ".claude" / "agents",
    ROOT / ".claude" / "skills" / "ux-review",
    ROOT / "context",
    ROOT / "src" / "saber" / "app",
    REVIEWS,
]

# Tools that cannot change files or send anything anywhere.
SAFE_TOOLS = {
    "AskUserQuestion",
    "SendMessage",
    "SubagentHandback",
    "ToolSearch",
    "mcp__ccd_session__mark_chapter",
    "mcp__ccd_turn__update_plan",
    "mcp__ccd_turn__wrap_up",
    "mcp__ccd_view__show_pane",
}

# Browser pane tools that only look at or click the local dashboard. Left out on purpose:
# javascript_tool (runs code in the page), file_upload, and form_input (no forms to submit).
BROWSER = "mcp__Claude_Browser__"
SAFE_BROWSER = {
    "browser_batch",
    "computer",
    "find",
    "get_page_text",
    "preview_list",
    "preview_logs",
    "read_console_messages",
    "read_network_requests",
    "read_page",
    "resize_window",
    "tabs_context",
    "tabs_create",
    "tabs_select",
}

# The only shell commands: which code the report describes.
EXACT_COMMANDS = {
    "git branch --show-current",
    "git log --oneline -1",
}


def resolve(path: str) -> Path:
    """Absolute path with `..` and links resolved; relative paths start at the repo root."""
    return Path(os.path.normcase((ROOT / path).resolve()))


def is_under(path: Path, folder: Path) -> bool:
    return path.is_relative_to(os.path.normcase(folder.resolve()))


def is_private(path: Path) -> bool:
    """Secrets, raw MLB data and database files (hard rules 2 and 3 in CLAUDE.md)."""
    is_env = path.name.startswith(".env") and path.name != ".env.example"
    return is_env or ".duckdb" in path.name or is_under(path, ROOT / "data")


def is_readable(path_text: str) -> bool:
    path = resolve(path_text)
    if is_private(path):
        return False
    top_level_doc = path.parent == resolve(".") and path.suffix == ".md"
    return top_level_doc or any(is_under(path, folder) for folder in READABLE)


def is_local_dashboard(url: str) -> bool:
    if url in {"back", "forward"}:
        return True
    parsed = urlparse(url if "://" in url else f"http://{url}")
    return parsed.hostname in {"localhost", "127.0.0.1"} and parsed.port == DASHBOARD_PORT


def check_browser(name: str, args: dict) -> str | None:
    if name in SAFE_BROWSER:
        if name == "browser_batch":
            for action in args.get("actions", []):
                inner = action.get("name", "").removeprefix(BROWSER)
                if reason := check_browser(inner, action.get("input", {})):
                    return reason
        return None
    if name == "navigate":
        url = str(args.get("url", ""))
        return (
            None
            if is_local_dashboard(url)
            else f"the panel browses only localhost:{DASHBOARD_PORT}."
        )
    if name == "preview_start":
        if args.get("name") == DASHBOARD_SERVER and "url" not in args:
            return None
        return f"start only the {DASHBOARD_SERVER} server from .claude/launch.json."
    if name == "preview_stop":
        return None
    return f"{BROWSER}{name} is not on the panel's list (it could change the page or send data)."


def check(tool: str, args: dict, agent: str | None = None) -> str | None:
    """Reason to block this tool call, or None to let it through."""
    if tool in SAFE_TOOLS:
        return None
    if tool.startswith(BROWSER):
        if agent == "ux-panelist":
            return "panelists review the explorer's evidence; ask for another look instead."
        return check_browser(tool.removeprefix(BROWSER), args)
    if tool in {"Write", "Edit"}:
        path = resolve(args["file_path"])
        if is_under(path, REVIEWS) and path.suffix == ".md":
            return None
        return "the panel can only write .md files inside ux-reviews/."
    if tool == "Read":
        if is_readable(args["file_path"]):
            return None
        return "the panel reads only its own files, top-level docs, context/ and src/saber/app/."
    if tool in {"Glob", "Grep"}:
        # No path means the whole repo, which would include data/ and .env.
        if not is_readable(args.get("path") or "."):
            return "give a path in src/saber/app/, context/, .claude/ux-panel/ or ux-reviews/."
        return None
    if tool in {"Bash", "PowerShell"}:
        if args["command"].strip() in EXACT_COMMANDS:
            return None
        return "the only shell commands are `git branch --show-current` and `git log --oneline -1`."
    if tool == "Agent" and agent is None and args.get("subagent_type") in SUBAGENTS:
        return None
    return f"{tool} is not on the UX panel's read-only tool list."


def main() -> int:
    try:
        call = json.load(sys.stdin)
        reason = check(call["tool_name"], call["tool_input"], call.get("agent_type"))
    except Exception as exc:  # fail closed: an unexpected input must never slip through
        reason = f"the guard could not check this call ({type(exc).__name__}: {exc})."
    if reason is None:
        return 0
    print(
        f"UX review mode: {reason} Do not look for a workaround; note it in the report if needed.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
