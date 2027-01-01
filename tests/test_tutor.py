"""The /tutor skill's safety: no file edits while explaining, and the read-only query runner."""

import importlib.util
import re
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


query = _load("query")


def _frontmatter(path: Path) -> str:
    return path.read_text(encoding="utf-8").split("---")[1]


def test_tutor_cannot_edit_files_in_the_turn_it_starts():
    line = re.search(r"^disallowed-tools: (.+)$", _frontmatter(SKILL / "SKILL.md"), re.M)
    assert line and {"Edit", "Write", "NotebookEdit"} <= set(line[1].split(", "))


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
