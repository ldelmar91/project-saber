"""The /tutor skill's safety: the guard hook and the read-only query runner."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".claude" / "skills" / "tutor"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"tutor_{name}", SKILL / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load("guard")
query = _load("query")

QUERY = "uv run --no-sync python .claude/skills/tutor/query.py"


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("Read", {"file_path": str(ROOT / "src/saber/load.py")}),
        ("Read", {"file_path": str(ROOT / ".env.example")}),
        ("Grep", {"pattern": "as_of"}),
        ("Grep", {"pattern": "as_of", "glob": "**/*.sql"}),
        ("Glob", {"pattern": "sql/**/*.sql"}),
        ("Write", {"file_path": str(ROOT / "tutor-notes/2025-idea.md")}),
        ("Edit", {"file_path": str(ROOT / "tutor-notes/q/games.sql")}),
        ("Agent", {"subagent_type": "web-fetch"}),
        ("Bash", {"command": "git log --oneline -5"}),
        ("Bash", {"command": "git show HEAD:src/saber/load.py"}),
        ("Bash", {"command": "git diff main..HEAD --stat"}),
        ("PowerShell", {"command": "gh pr view 6 --comments"}),
        ("Bash", {"command": "uv run --no-sync saber status"}),
        ("Bash", {"command": f"{QUERY} tutor-notes/q/games.sql"}),
    ],
)
def test_guard_allows_reading_and_notes(tool, args):
    assert guard.check(tool, args) is None


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("Write", {"file_path": str(ROOT / "PROGRESS.md")}),
        ("Edit", {"file_path": str(ROOT / "src/saber/load.py")}),
        ("Write", {"file_path": str(ROOT / "tutor-notes/../README.md")}),
        ("Write", {"file_path": str(ROOT / "tutor-notes-2/idea.md")}),
        ("Write", {"file_path": str(ROOT / "tutor-notes/run.py")}),
        ("Edit", {"file_path": str(SKILL / "guard.py")}),
        ("NotebookEdit", {"notebook_path": str(ROOT / "tutor-notes/a.ipynb")}),
        ("Read", {"file_path": str(ROOT / ".env")}),
        ("Read", {"file_path": str(ROOT / "data/raw/schedule/2025-04-01.json")}),
        ("Grep", {"pattern": "KEY", "path": str(ROOT / ".env")}),
        ("Grep", {"pattern": "KEY", "glob": "*"}),
        ("Agent", {"subagent_type": "general-purpose"}),
        ("Agent", {}),
        ("Skill", {"skill": "wrap-session"}),
        ("mcp__some_server__send_message", {}),
    ],
)
def test_guard_blocks_other_tools(tool, args):
    assert guard.check(tool, args)


@pytest.mark.parametrize(
    "command",
    [
        "rm README.md",
        "echo hi > README.md",
        "git commit -m x",
        "git push",
        "git switch main",
        "git branch new-branch",
        "git branch -D main",
        "git -c core.pager=x log",
        "git log; rm README.md",
        "git log && rm README.md",
        "git log | tee README.md",
        "git log\nrm README.md",
        "git log $(rm README.md)",
        "git log `rm README.md`",
        "git diff --output=README.md",
        "git diff --outp=README.md",
        "git diff --no-index pyproject.toml .env",
        "git diff ../a ../b",
        "gh pr merge 6",
        "gh pr view 6 --web",
        "uv run saber backfill",
        "uv run --no-sync saber backfill",
        "uv add requests",
        "python -c pass",
        f"{QUERY} tutor-notes/../evil.sql",
        f"{QUERY} tutor-notes/q.sql; rm README.md",
        "",
    ],
)
@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
def test_guard_blocks_other_commands(tool, command):
    assert guard.check(tool, {"command": command})


def _run_hook(stdin: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SKILL / "guard.py")], input=stdin, capture_output=True, text=True
    )


def test_hook_exit_codes():
    ok = {"tool_name": "Read", "tool_input": {"file_path": str(ROOT / "README.md")}}
    bad = {"tool_name": "Write", "tool_input": {"file_path": str(ROOT / "README.md")}}
    assert _run_hook(json.dumps(ok)).returncode == 0
    blocked = _run_hook(json.dumps(bad))
    assert blocked.returncode == 2
    assert "tutor-notes/" in blocked.stderr


@pytest.mark.parametrize("stdin", ["", "not json", "[]", '{"tool_name": "Write"}'])
def test_hook_blocks_when_it_cannot_check(stdin):
    assert _run_hook(stdin).returncode == 2


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "test.duckdb"
    with duckdb.connect(str(path)) as con:
        con.execute("create table games as select range as game_pk from range(60)")
    return path


def test_query_reads_and_caps_rows(db):
    columns, rows = query.run_select(db, "with g as (from games) select game_pk from g;")
    assert columns == ["game_pk"]
    assert len(rows) == query.MAX_ROWS + 1


@pytest.mark.parametrize(
    "sql",
    [
        "drop table games",
        "insert into games values (1)",
        "select 1; select 2",
        "copy games to 'out.csv'",
        "attach 'other.duckdb'",
        "set enable_external_access = true",
        "",
    ],
)
def test_query_rejects_anything_but_one_select(db, sql):
    with pytest.raises((ValueError, duckdb.Error)):
        query.run_select(db, sql)


def test_query_cannot_read_other_files(db, tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("x")
    with pytest.raises(duckdb.Error):
        query.run_select(db, f"select * from read_text('{secret.as_posix()}')")
