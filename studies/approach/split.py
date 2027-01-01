"""Choose the held-back hitters, once (PLAN.md §6).

    uv run python studies/approach/split.py

Reads the example hitters' player IDs from data/studies/approach/example_ids.txt, one per line.
Writes data/studies/approach/split.csv, which is private. If that file is already there, this only
checks that the split still comes out the same; it never replaces it.
"""

from __future__ import annotations

import csv
import io
from collections import Counter
from pathlib import Path

import duckdb

from saber.config import SEASON, get_settings

SPLIT_SQL = Path(__file__).parent / "sql" / "01_split.sql"
MIN_PITCHES = 1_000
PHRASE = "s1-approach-2025"
COLUMNS = ["player_id", "bats", "pitches", "pitches_third", "is_example", "half"]


def split_hitters(
    con: duckdb.DuckDBPyConnection,
    example_ids: list[str],
    season: int = SEASON,
    min_pitches: int = MIN_PITCHES,
) -> list[dict]:
    """One row per hitter, saying which half they are in."""
    cursor = con.execute(
        SPLIT_SQL.read_text(encoding="utf-8"),
        {
            "season": season,
            "min_pitches": min_pitches,
            "phrase": PHRASE,
            "example_ids": example_ids,
        },
    )
    rows = [dict(zip(COLUMNS, row, strict=True)) for row in cursor.fetchall()]
    if no_side := [r["player_id"] for r in rows if r["bats"] is None]:
        raise ValueError(f"No batting side for {no_side}")
    building = {r["player_id"] for r in rows if r["half"] == "building"}
    if misplaced := set(example_ids) - building:
        raise ValueError(f"Examples not in the building half: {sorted(misplaced)}")
    return rows


def to_csv(rows: list[dict]) -> str:
    """The rows as CSV text."""
    out = io.StringIO()
    writer = csv.DictWriter(out, COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def save_once(path: Path, text: str) -> bool:
    """Write the split if there isn't one yet. Raise if the saved one is different."""
    if not path.exists():
        path.write_text(text, encoding="utf-8", newline="\n")
        return True
    if path.read_text(encoding="utf-8") != text:
        raise ValueError(f"{path} holds a different split. It must not change once chosen.")
    return False


def summary(rows: list[dict]) -> str:
    """Hitters in each group and half. Counts only, so it is safe to publish."""
    counts = Counter((r["bats"], r["pitches_third"], r["half"]) for r in rows)
    lines = ["bats  third  building  held_back"]
    for bats, third in sorted({key[:2] for key in counts}):
        building, held_back = (counts[bats, third, half] for half in ("building", "held_back"))
        lines.append(f"{bats:<4}  {third:>5}  {building:>8}  {held_back:>9}")
    totals = Counter(r["half"] for r in rows)
    lines.append(f"total        {totals['building']:>8}  {totals['held_back']:>9}")
    return "\n".join(lines)


def main() -> None:
    settings = get_settings()
    folder = settings.data_dir / "studies" / "approach"
    example_ids = (folder / "example_ids.txt").read_text(encoding="utf-8").split()
    with duckdb.connect(str(settings.db_path), read_only=True) as con:
        rows = split_hitters(con, example_ids)
    path = folder / "split.csv"
    print("Saved" if save_once(path, to_csv(rows)) else "Unchanged", path)
    print(summary(rows))


if __name__ == "__main__":
    main()
