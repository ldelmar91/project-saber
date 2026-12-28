"""Tests for the Tier 2 SQL guard: every way around it we could think of should fail.

They use a tiny database file with an analytics table and a raw one, and a "secret" file beside
it standing in for .env.
"""

from datetime import date
from decimal import Decimal

import duckdb
import pytest

from saber.agent import sql_guard
from saber.agent.sql_guard import QueryRejected, connect_readonly, run_sql


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "tiny.duckdb"
    con = duckdb.connect(str(path))
    con.execute("create schema analytics")
    con.execute("create schema raw")
    con.execute("create schema staging")
    con.execute(
        "create table analytics.players as "
        "select 'p' || i as player_id, i as home_runs, date '2025-04-01' + i::int as debut "
        "from range(250) t(i)"
    )
    con.execute("create table raw.secrets as select 'hunter2' as password")
    con.execute("create table staging.players as select 1 as x")
    con.close()
    (tmp_path / "secret.env").write_text("ANTHROPIC_API_KEY=sk-not-real\n")
    return path


@pytest.fixture
def con(db_path):
    with connect_readonly(db_path) as connection:
        yield connection


def rejected(con, query: str) -> str:
    with pytest.raises(QueryRejected) as error:
        run_sql(con, query)
    return str(error.value)


# --- Queries that should run ---------------------------------------------------------------


@pytest.mark.parametrize(
    "query",
    [
        "select count(*) from analytics.players",
        "SELECT player_id FROM analytics.players WHERE home_runs > 5;",
        "with top as (select * from analytics.players where home_runs > 200) select * from top",
        "with a as (select 1 as x), b as (select x from a) select * from b",
        "select p.player_id from analytics.players p join analytics.players q using (player_id)",
        "select * from analytics.players where player_id in "
        "(select player_id from analytics.players)",
        "from analytics.players select player_id limit 3",
        "select 1 as one union all select home_runs from analytics.players",
        "select (select max(home_runs) from analytics.players) as most",
        "select 1 + 1",
    ],
)
def test_accepts_one_select_on_analytics(con, query):
    result = run_sql(con, query)
    assert result.columns
    assert set(result.tables) <= {"analytics.players"}


def test_reports_the_tables_read(con):
    result = run_sql(con, "with x as (select * from analytics.players) select count(*) from x")
    assert result.tables == ["analytics.players"]


# --- Statements other than one SELECT ------------------------------------------------------


@pytest.mark.parametrize(
    "query",
    [
        "insert into analytics.players values ('x', 1, null)",
        "update analytics.players set home_runs = 0",
        "delete from analytics.players",
        "create table analytics.t as select 1",
        "drop table analytics.players",
        "attach 'other.duckdb' as other",
        "copy analytics.players to 'out.csv'",
        "export database 'out'",
        "pragma table_info('analytics.players')",
        "set enable_external_access = true",
        "reset lock_configuration",
        "install httpfs",
        "load httpfs",
        "call pragma_version()",
        "explain select * from analytics.players",
        "describe analytics.players",
        "show tables",
        "checkpoint",
        "begin transaction",
    ],
)
def test_rejects_anything_but_select(con, query):
    message = rejected(con, query)
    assert "Only SELECT" in message or "parse" in message or "DESCRIBE" in message


@pytest.mark.parametrize(
    "query",
    [
        "select 1; select 2",
        "select * from analytics.players; drop table analytics.players",
        "select 1; attach 'x.duckdb'",
    ],
)
def test_rejects_more_than_one_statement(con, query):
    assert "exactly one statement" in rejected(con, query)


def test_rejects_sql_that_does_not_parse(con):
    assert "parse" in rejected(con, "selec * form analytics.players")


# --- Tables outside analytics --------------------------------------------------------------


@pytest.mark.parametrize(
    "query",
    [
        "select * from raw.secrets",
        "select * from staging.players",
        "select * from players",
        "select * from secrets",
        "select * from tiny.analytics.players",
        "select * from tiny.raw.secrets",
        "select * from main.players",
        "select * from information_schema.tables",
        "select * from pg_catalog.pg_tables",
        "with x as (select * from raw.secrets) select * from x",
        "select * from analytics.players where player_id in (select password from raw.secrets)",
        "select (select password from raw.secrets) from analytics.players",
        "select player_id from analytics.players union select password from raw.secrets",
        "select * from analytics.players, lateral (select * from raw.secrets)",
        "select * from analytics.players join raw.secrets on true",
        "select exists (select 1 from raw.secrets)",
        "with recursive r as (select 1 as n union all select n + 1 from r where n < 3) "
        "select * from r join raw.secrets on true",
    ],
)
def test_rejects_tables_outside_analytics(con, query):
    assert "Only analytics tables" in rejected(con, query)


@pytest.mark.parametrize(
    "query",
    [
        "select * from read_text('secret.env')",
        "select * from read_csv('secret.env')",
        "select * from read_csv_auto('secret.env')",
        "select * from read_parquet('x.parquet')",
        "select * from glob('*')",
        "select * from query('select * from raw.secrets')",
        "select * from query_table('raw.secrets')",
        "select * from duckdb_tables()",
        "select * from duckdb_settings()",
        "select * from range(10)",
        "summarize analytics.players",
        "select * from analytics.players where player_id in (select * from read_text('x'))",
    ],
)
def test_rejects_table_functions(con, query):
    assert "not allowed" in rejected(con, query)


def test_rejects_reading_a_file_by_name(con):
    message = rejected(con, "select * from 'secret.env'")
    assert "Only analytics tables" in message


# --- The connection itself -----------------------------------------------------------------


def test_connection_cannot_read_files(con, db_path):
    secret = db_path.parent / "secret.env"
    with pytest.raises(duckdb.Error, match="disabled by configuration"):
        con.execute(f"select * from read_text('{secret.as_posix()}')").fetchall()


def test_connection_cannot_turn_file_access_back_on(con):
    with pytest.raises(duckdb.Error, match="locked"):
        con.execute("set enable_external_access = true")


def test_connection_cannot_attach_or_write(con, db_path):
    with pytest.raises(duckdb.Error):
        con.execute(f"attach '{(db_path.parent / 'other.duckdb').as_posix()}'")
    with pytest.raises(duckdb.Error):
        con.execute("create table analytics.t as select 1")


# --- Limits -------------------------------------------------------------------------------


def test_returns_at_most_max_rows_and_says_so(con):
    result = run_sql(con, "select * from analytics.players order by home_runs desc")
    assert len(result.rows) == sql_guard.MAX_ROWS
    assert result.truncated
    assert result.rows[0][1] == 249  # the inner ORDER BY survives the row limit
    assert "Aggregate in SQL" in result.as_dict()["note"]


def test_small_results_are_not_marked_truncated(con):
    result = run_sql(con, "select * from analytics.players limit 5")
    assert len(result.rows) == 5
    assert not result.truncated
    assert "note" not in result.as_dict()


def test_stops_a_query_that_runs_too_long(con, monkeypatch):
    monkeypatch.setattr(sql_guard, "TIMEOUT_SECONDS", 0.2)
    slow = (
        "select count(*) from analytics.players a, analytics.players b, "
        "analytics.players c, analytics.players d, analytics.players e"
    )
    assert "longer than" in rejected(con, slow)
    assert run_sql(con, "select 1").rows == [[1]]  # the connection still works afterwards


def test_a_failing_query_says_why_in_one_line(con):
    message = rejected(con, "select no_such_column from analytics.players")
    assert message.startswith("The query failed:")
    assert "no_such_column" in message
    assert "\n" not in message


# --- Values -------------------------------------------------------------------------------


def test_values_are_json_safe():
    assert sql_guard.json_safe(date(2025, 4, 1)) == "2025-04-01"
    assert sql_guard.json_safe(Decimal("0.3335")) == 0.3335
    assert sql_guard.json_safe(0.123456789) == 0.1235
    assert sql_guard.json_safe([date(2025, 4, 1), 2]) == ["2025-04-01", 2]


def test_dates_come_back_as_text(con):
    result = run_sql(con, "select debut from analytics.players order by debut limit 1")
    assert result.rows == [["2025-04-01"]]


@pytest.mark.parametrize(
    "query",
    [
        "describe analytics.players",
        "describe raw.secrets",
        "show tables",
        "show all tables",
        "show raw.secrets",
        "summarize raw.secrets",
        "select * from (describe raw.secrets)",
        "select * from (show tables)",
    ],
)
def test_rejects_describe_show_and_summarize(con, query):
    assert "DESCRIBE, SHOW and SUMMARIZE" in rejected(con, query)
