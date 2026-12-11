"""M0 smoke tests: the package imports, settings resolve, DuckDB works, the CLI runs."""

from pathlib import Path

import duckdb

from saber.cli import main
from saber.config import get_settings


def test_settings_defaults(monkeypatch):
    monkeypatch.delenv("SABER_DATA_DIR", raising=False)
    monkeypatch.delenv("SABER_DB_PATH", raising=False)
    s = get_settings()
    assert s.data_dir == Path("data")
    assert s.db_path == Path("data/saber.duckdb")
    assert s.raw_dir == Path("data/raw")


def test_settings_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("SABER_DB_PATH", raising=False)
    assert get_settings().db_path == tmp_path / "saber.duckdb"


def test_duckdb_in_memory():
    con = duckdb.connect()
    assert con.execute("select 40 + 2").fetchone() == (42,)


def test_cli_status(capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    assert main(["status"]) == 0
    assert "not created yet" in capsys.readouterr().out


def test_cli_stub_returns_nonzero():
    assert main(["backfill"]) == 2
