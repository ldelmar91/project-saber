"""The /ux-review skill's safety: the guard hook that keeps the UX panel read-only."""

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".claude" / "skills" / "ux-review"
AGENTS = ROOT / ".claude" / "agents"

_spec = importlib.util.spec_from_file_location("ux_guard", SKILL / "guard.py")
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)

B = "mcp__Claude_Browser__"


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("Read", {"file_path": str(ROOT / "PROGRESS.md")}),
        ("Read", {"file_path": str(ROOT / "src/saber/app/views.py")}),
        ("Read", {"file_path": str(ROOT / "context/metrics.md")}),
        ("Read", {"file_path": str(ROOT / ".claude/ux-panel/users/casual-fan.md")}),
        ("Read", {"file_path": str(ROOT / "ux-reviews/2026-12-28-quick/evidence.md")}),
        ("Grep", {"pattern": "st.tabs", "path": str(ROOT / "src/saber/app")}),
        ("Glob", {"pattern": "*/report.md", "path": "ux-reviews"}),
        ("Write", {"file_path": str(ROOT / "ux-reviews/2026-12-28-quick/report.md")}),
        ("Edit", {"file_path": str(ROOT / "ux-reviews/decisions.md")}),
        ("Bash", {"command": "git log --oneline -1"}),
        ("PowerShell", {"command": "git branch --show-current"}),
        ("Agent", {"subagent_type": "ux-explorer"}),
        ("Agent", {"subagent_type": "ux-panelist"}),
        ("SendMessage", {"to": "x", "message": "look again"}),
        (f"{B}preview_start", {"name": "ux-review-dashboard"}),
        (f"{B}preview_stop", {"serverId": "x"}),
        (f"{B}navigate", {"url": "http://localhost:8517/"}),
        (f"{B}navigate", {"url": "localhost:8517"}),
        (f"{B}navigate", {"url": "back"}),
        (f"{B}computer", {"action": "left_click", "ref": "ref_1"}),
        (f"{B}read_page", {}),
        (f"{B}resize_window", {"preset": "mobile"}),
        (
            f"{B}browser_batch",
            {"actions": [{"name": "computer", "input": {"action": "screenshot"}}]},
        ),
    ],
)
def test_guard_allows_the_review(tool, args):
    assert guard.check(tool, args) is None


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("Write", {"file_path": str(ROOT / "PROGRESS.md")}),
        ("Edit", {"file_path": str(ROOT / "src/saber/app/dashboard.py")}),
        ("Edit", {"file_path": str(ROOT / ".claude/ux-panel/panel/content-writer.md")}),
        ("Edit", {"file_path": str(SKILL / "guard.py")}),
        ("Write", {"file_path": str(ROOT / "ux-reviews/../README.md")}),
        ("Write", {"file_path": str(ROOT / "ux-reviews-2/report.md")}),
        ("Write", {"file_path": str(ROOT / "ux-reviews/run.py")}),
        ("Read", {"file_path": str(ROOT / ".env")}),
        ("Read", {"file_path": str(ROOT / "data/saber.duckdb")}),
        ("Read", {"file_path": str(ROOT / "src/saber/metrics.py")}),
        ("Read", {"file_path": str(ROOT / "sql/metrics/05_standings.sql")}),
        ("Read", {"file_path": "C:/Windows/win.ini"}),
        ("Grep", {"pattern": "KEY"}),
        ("Grep", {"pattern": "KEY", "path": str(ROOT / "data")}),
        ("Glob", {"pattern": "**/*", "path": str(ROOT)}),
        ("Bash", {"command": "git commit -m x"}),
        ("Bash", {"command": "git log --oneline -1; rm README.md"}),
        ("PowerShell", {"command": "uv run saber load"}),
        ("Agent", {"subagent_type": "general-purpose"}),
        ("Agent", {}),
        ("Skill", {"skill": "wrap-session"}),
        ("NotebookEdit", {"notebook_path": str(ROOT / "ux-reviews/a.ipynb")}),
        (f"{B}navigate", {"url": "https://www.fangraphs.com"}),
        (f"{B}navigate", {"url": "http://localhost:8501/"}),
        (f"{B}navigate", {"url": "http://localhost.evil.com:8517/"}),
        (f"{B}preview_start", {"name": "dashboard"}),
        (f"{B}preview_start", {"url": "https://example.com"}),
        (f"{B}javascript_tool", {"text": "1"}),
        (f"{B}file_upload", {}),
        (f"{B}form_input", {"ref": "ref_1", "value": "x"}),
        (f"{B}browser_batch", {"actions": [{"name": "javascript_tool", "input": {}}]}),
        (f"{B}browser_batch", {"actions": [{"name": "navigate", "input": {"url": "x.com"}}]}),
        ("mcp__claude-in-chrome__navigate", {"url": "http://localhost:8517"}),
        ("mcp__some_server__send_message", {}),
    ],
)
def test_guard_blocks_everything_else(tool, args):
    assert guard.check(tool, args)


def test_subagents_cannot_start_agents():
    assert guard.check("Agent", {"subagent_type": "ux-panelist"}, agent="ux-explorer")


def test_panelists_cannot_use_the_browser():
    assert guard.check(f"{B}read_page", {}, agent="ux-panelist")
    assert guard.check(f"{B}read_page", {}, agent="ux-explorer") is None


def _run_hook(stdin: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SKILL / "guard.py")], input=stdin, capture_output=True, text=True
    )


def test_hook_exit_codes():
    ok = {"tool_name": "Read", "tool_input": {"file_path": str(ROOT / "PROGRESS.md")}}
    bad = {"tool_name": "Write", "tool_input": {"file_path": str(ROOT / "PROGRESS.md")}}
    panelist = {"tool_name": f"{B}read_page", "tool_input": {}, "agent_type": "ux-panelist"}
    assert _run_hook(json.dumps(ok)).returncode == 0
    blocked = _run_hook(json.dumps(bad))
    assert blocked.returncode == 2
    assert "ux-reviews/" in blocked.stderr
    assert _run_hook(json.dumps(panelist)).returncode == 2


@pytest.mark.parametrize("stdin", ["", "not json", "[]", '{"tool_name": "Write"}'])
def test_hook_blocks_when_it_cannot_check(stdin):
    assert _run_hook(stdin).returncode == 2


@pytest.mark.parametrize("path", [SKILL / "SKILL.md", *AGENTS.glob("ux-*.md")])
def test_every_entry_point_runs_the_guard(path):
    """The skill and both subagents must load guard.py as a blocking PreToolUse hook."""
    front = path.read_text(encoding="utf-8").split("---")[1]
    assert "PreToolUse:" in front
    assert ".claude/skills/ux-review/guard.py" in front
    assert "onFailure: block" in front


def test_launch_config_matches_the_guard():
    launch = json.loads((ROOT / ".claude" / "launch.json").read_text(encoding="utf-8"))
    config = {c["name"]: c for c in launch["configurations"]}[guard.DASHBOARD_SERVER]
    assert config["port"] == guard.DASHBOARD_PORT
    assert str(guard.DASHBOARD_PORT) in config["runtimeArgs"]


def test_ux_reviews_is_gitignored():
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert re.search(r"^ux-reviews/$", gitignore, re.MULTILINE)
