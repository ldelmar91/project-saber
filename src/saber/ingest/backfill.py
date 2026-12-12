"""Cache-first backfill: one schedule file per day, one boxscore file per final game.

The file path is the cache key. A file that exists is never requested again, so a rerun
resumes where the last one stopped. Nothing here touches the database or the sim clock.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from saber.ingest.client import StatsApiClient


@dataclass
class BackfillResult:
    days: int = 0
    games: int = 0
    downloaded: int = 0
    cached: int = 0


def iter_days(start: date, end: date) -> Iterator[date]:
    """Yield every date from start to end, inclusive."""
    for offset in range((end - start).days + 1):
        yield start + timedelta(days=offset)


def final_games(schedule: dict[str, Any], day: date) -> list[dict[str, Any]]:
    """Return the schedule entries of games whose result counts on `day`.

    Two quirks of the schedule endpoint matter here:
    - Postponed games have abstractGameState "Final", so test codedGameState == "F" instead.
      "F" also covers games that were completed early.
    - A suspended game is listed on its start date and again on the date it resumed, both
      times with officialDate set to the start date. Matching officialDate keeps it once.
    """
    return [
        game
        for listing in schedule["dates"]
        for game in listing["games"]
        if game["status"]["codedGameState"] == "F" and game["officialDate"] == day.isoformat()
    ]


def backfill(
    client: StatsApiClient,
    raw_dir: Path,
    start: date,
    end: date,
    log: Callable[[str], None] = print,
) -> BackfillResult:
    """Fetch schedules and boxscores for start..end into raw_dir, skipping cached files."""
    result = BackfillResult()
    for day in iter_days(start, end):
        schedule_path = raw_dir / "schedule" / f"{day.isoformat()}.json"
        params = {"sportId": 1, "date": day.isoformat(), "gameType": "R"}
        _fetch_to_cache(client, schedule_path, "schedule", params, result)

        games = final_games(json.loads(schedule_path.read_bytes()), day)
        for game in games:
            game_pk = game["gamePk"]
            boxscore_path = raw_dir / "boxscore" / f"{game_pk}.json"
            _fetch_to_cache(client, boxscore_path, f"game/{game_pk}/boxscore", None, result)

        result.days += 1
        result.games += len(games)
        log(f"{day}  {len(games):>2} games  ({result.downloaded} files downloaded so far)")
    return result


def _fetch_to_cache(
    client: StatsApiClient,
    path: Path,
    endpoint: str,
    params: dict[str, str | int] | None,
    result: BackfillResult,
) -> None:
    if path.exists():
        result.cached += 1
        return
    body = client.get(endpoint, params)
    # Write to a temp name, then rename: a run killed mid-write never leaves a broken cache file.
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_bytes(body)
    partial.replace(path)
    result.downloaded += 1
