"""Tests that keep context/schema.md in step with the analytics tables.

The agent writes its own SQL from schema.md, so a table or column missing from it is a column the
agent can't find, and one that no longer exists is a query that fails.
"""

import re

import duckdb
import pytest

from saber.config import REPO_DIR, get_settings

SCHEMA_MD = REPO_DIR / "context" / "schema.md"


def schema_sections() -> dict[str, str]:
    """Each `### table` section of schema.md, keyed by table name."""
    sections: dict[str, str] = {}
    name = None
    for line in SCHEMA_MD.read_text(encoding="utf-8").splitlines():
        if line.startswith("### "):
            name = line.removeprefix("### ").strip()
            sections[name] = ""
        elif line.startswith("## "):
            name = None
        elif name:
            sections[name] += line + "\n"
    return sections


def analytics_sql_tables() -> set[str]:
    """Table names from sql/analytics, whose files are named NN_<table>.sql."""
    return {path.stem.split("_", 1)[1] for path in (REPO_DIR / "sql" / "analytics").glob("*.sql")}


def test_schema_md_documents_every_analytics_model_and_nothing_else():
    assert set(schema_sections()) == analytics_sql_tables()


def test_every_section_has_grain_key_and_columns():
    for table, text in schema_sections().items():
        assert "**Grain:**" in text and "**Key:**" in text, table
        assert "**Columns:**" in text, table


@pytest.mark.data
def test_schema_md_lists_every_column_of_every_analytics_table():
    con = duckdb.connect(str(get_settings().db_path), read_only=True)
    try:
        rows = con.execute(
            "select table_name, column_name from information_schema.columns "
            "where table_schema = 'analytics'"
        ).fetchall()
    finally:
        con.close()
    sections = schema_sections()
    missing = []
    for table, column in rows:
        named = set(re.findall(r"`([a-z0-9_]+)`", sections.get(table, "")))
        if column not in named:
            missing.append(f"{table}.{column}")
    assert not missing, f"add these to context/schema.md: {sorted(missing)}"


@pytest.mark.data
def test_schema_md_lists_every_pitch_outcome():
    """The agent filters on these values, so one missing here is one it would have to guess."""
    documented = set(re.findall(r"`(\w+)`", schema_sections()["fct_pitches"]))
    con = duckdb.connect(str(get_settings().db_path), read_only=True)
    try:
        rows = con.execute(
            "select distinct pitch_description from analytics.fct_pitches"
            " where pitch_description is not null"
        ).fetchall()
    finally:
        con.close()
    missing = {value for (value,) in rows} - documented
    assert rows and not missing, f"add these to context/schema.md: {sorted(missing)}"


@pytest.mark.data
def test_the_curveball_rule_covers_every_curveball_type():
    """metrics.md decision 18 lists the codes, so a curve type missing there is never counted."""
    text = (REPO_DIR / "context" / "metrics.md").read_text(encoding="utf-8")
    [rule] = re.findall(r"\*\*Curveball\*\* is `pitch_type in \((.+?)\)`", text)
    con = duckdb.connect(str(get_settings().db_path), read_only=True)
    try:
        rows = con.execute(
            "select distinct pitch_type from analytics.fct_pitches where pitch_name ilike '%curve%'"
        ).fetchall()
    finally:
        con.close()
    assert {code for (code,) in rows} == set(re.findall(r"\w+", rule))


EXAMPLES_MD = REPO_DIR / "context" / "examples.md"


def example_queries() -> list[str]:
    """Every ```sql block in examples.md."""
    return re.findall(r"```sql\n(.*?)```", EXAMPLES_MD.read_text(encoding="utf-8"), re.S)


def test_every_example_is_one_select_on_analytics_only():
    queries = example_queries()
    assert len(queries) >= 10
    for sql in queries:
        assert sql.lstrip().startswith(("select", "with")), sql[:60]
        assert ";" not in sql, sql[:60]
        schemas = set(re.findall(r"\b(raw|staging|analytics|main)\.", sql))
        assert schemas == {"analytics"}, sql[:60]


def test_ranked_examples_keep_ties():
    """`limit` cuts off players or teams tied at the end, and the agent copies these queries."""
    queries = example_queries()
    assert not [sql[:60] for sql in queries if re.search(r"\blimit\b", sql)]
    assert sum("qualify rank()" in sql for sql in queries) >= 8


@pytest.mark.data
def test_every_example_runs_and_returns_rows():
    con = duckdb.connect(str(get_settings().db_path), read_only=True)
    try:
        for sql in example_queries():
            assert con.execute(sql).fetchall(), sql[:60]
    finally:
        con.close()


@pytest.mark.data
def test_every_example_passes_the_agents_sql_guard():
    from saber.agent.sql_guard import connect_readonly, run_sql

    with connect_readonly(get_settings().db_path) as con:
        for sql in example_queries():
            assert run_sql(con, sql).rows, sql[:60]
