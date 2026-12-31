"""Studies are public, so nothing that can carry data may be committed under studies/."""

import subprocess
from pathlib import Path, PurePosixPath

import pytest

ROOT = Path(__file__).resolve().parents[1]

# A list of what is allowed, so a data format nobody thought of fails too. Altair's HTML, JSON
# and SVG are left out on purpose: they carry the chart's data inside the file.
ALLOWED = {".md", ".sql", ".py", ".png"}
# Hand-written files are far smaller than this. A pasted table of data usually isn't.
MAX_TEXT_BYTES = 100_000


def _not_allowed(path: str) -> bool:
    return PurePosixPath(path).suffix.lower() not in ALLOWED


def _study_files() -> list[str]:
    """Files under studies/ that are in git, or would be after `git add`."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "studies"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    return [path for path in listed.split("\0") if path]


@pytest.mark.parametrize(
    "path",
    [
        "studies/approach/scores.csv",
        "studies/approach/scores.parquet",
        "studies/approach/work.duckdb",
        "studies/approach/work.duckdb.wal",
        "studies/approach/explore.ipynb",
        "studies/approach/chart.html",
        "studies/approach/chart.json",
        "studies/approach/chart.svg",
        "studies/approach/scores.xlsx",
        "studies/approach/scores.md.gz",
        "studies/approach/SCORES.CSV",
        "studies/approach/scores",
    ],
)
def test_data_and_notebooks_are_not_allowed(path):
    assert _not_allowed(path)


@pytest.mark.parametrize("name", ["PLAN.md", "sql/01_decisions.sql", "run.py", "chart.png"])
def test_study_files_are_allowed(name):
    assert not _not_allowed(f"studies/approach/{name}")


def test_no_data_files_under_studies():
    bad = [path for path in _study_files() if _not_allowed(path)]
    assert not bad, f"Move these to data/studies/, which git ignores: {bad}"


def test_no_oversized_text_under_studies():
    big = [
        path
        for path in _study_files()
        if not path.lower().endswith(".png")
        and (ROOT / path).is_file()
        and (ROOT / path).stat().st_size > MAX_TEXT_BYTES
    ]
    assert not big, f"Too large to be hand-written. Is there data pasted in? {big}"
