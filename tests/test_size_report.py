"""Tests for the size report, with a made-up source instead of real files."""

from saber.size_report import StepSize, cached_files, format_report, measure


def write(path, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)


def test_cached_files_use_the_season_folder_when_there_is_one(tmp_path):
    write(tmp_path / "savant" / "2024" / "a.csv", 1)
    write(tmp_path / "savant" / "2025" / "b.csv", 1)
    write(tmp_path / "lahman" / "Batting.csv", 1)
    assert [p.name for p in cached_files(tmp_path, "savant", 2025)] == ["b.csv"]
    assert [p.name for p in cached_files(tmp_path, "lahman", 2025)] == ["Batting.csv"]
    assert cached_files(tmp_path, "fangraphs", 2025) == []


def test_measure_reports_each_source_then_the_transforms(tmp_path):
    write(tmp_path / "made_up" / "file.csv", 1_500)

    def load(con, _raw_dir, season):
        con.execute("create table raw.made_up as select random() as n from range(200_000)")
        return {"made_up": 200_000}

    source, transform = measure(tmp_path, 2025, {"made_up": load})
    assert (source.name, source.download_bytes, source.rows) == ("made_up", 1_500, 200_000)
    assert source.database_bytes > 1_000_000  # 200,000 random 8-byte numbers barely compress
    assert source.seconds > 0
    assert (transform.name, transform.download_bytes) == ("transform", 0)


def test_format_report_adds_a_total():
    report = format_report(
        [StepSize("a", 1_000_000, 1.0, 1_000, 500_000), StepSize("b", 0, 2.0, 1, 1_500_000)]
    )
    assert report.splitlines()[-1] == "| total | 1.0 | 3.0 | 1,001 | 2.0 |"
