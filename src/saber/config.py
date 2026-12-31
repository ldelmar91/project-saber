"""Settings, read from environment variables (and a local .env file if present).

Nothing here knows what "today" is: "this season" means the latest loaded season.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

# Folders in the repo. They work because uv installs the package in editable mode.
REPO_DIR = Path(__file__).resolve().parents[2]
SQL_DIR = REPO_DIR / "sql"
REFERENCE_DIR = REPO_DIR / "reference"

SEASON = 2025
# 2025 regular season window (Tokyo Series opener through final day).
SEASON_START = date(2025, 3, 18)
SEASON_END = date(2025, 9, 28)
SEASON_GAMES = 2430  # every scheduled game was completed


@dataclass(frozen=True)
class SeasonWindow:
    """A regular season's first and last day, and how many games were completed."""

    start: date
    end: date
    games: int


# The seasons whose MLB Stats API files can be fetched. 2026 is only for M7's rehearsal: the
# warehouse still holds SEASON. The dates come from the API's own `seasons` list.
SEASON_WINDOWS = {
    2025: SeasonWindow(SEASON_START, SEASON_END, SEASON_GAMES),
    2026: SeasonWindow(date(2026, 3, 25), date(2026, 9, 27), 2429),
}


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    db_path: Path

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"


def get_settings() -> Settings:
    load_dotenv()  # no-op when .env is missing; never overrides real env vars
    data_dir = Path(os.environ.get("SABER_DATA_DIR", "data"))
    db_path = Path(os.environ.get("SABER_DB_PATH", data_dir / "saber.duckdb"))
    return Settings(data_dir=data_dir, db_path=db_path)
