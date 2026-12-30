"""Compare MLB game feeds with Savant's pitches and Retrosheet's plays (M7's test only).

A feed is the Stats API's pitch-by-pitch record of one game. Nothing here writes to a database.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb

from saber.download import write_cache_file
from saber.ingest.client import StatsApiClient

FEED_URL = "https://statsapi.mlb.com/api/v1.1/game/{}/feed/live"
# Ten 2025 games: the opener, a doubleheader, three suspended games, two that ran 13 innings, two
# where Retrosheet and the box score disagree on interference, and one suspended into the 10th.
GAMES = (
    778563, 778431, 776819, 777861, 777294, 777623, 778389, 777808, 776474, 776272,
)  # fmt: skip
Pitch = dict[str, Any]
PITCH_KEYS = ("game_pk", "at_bat_number", "pitch_number")
# How far apart two copies of a number can be when one is rounded. 0.11 unless listed.
ROUNDING = {"plate_x_feet": 0.011, "plate_z_feet": 0.011, "spin_rate": 1, "hit_distance_feet": 1}
HITS = {"single": 1, "double": 2, "triple": 3, "home_run": 4}


def fetch(client: StatsApiClient, raw_dir: Path) -> int:
    """Download the feeds that aren't cached yet, and return how many."""
    downloaded = 0
    for game_pk in GAMES:
        path = feed_path(raw_dir, game_pk)
        if not path.exists():
            write_cache_file(path, client.get(FEED_URL.format(game_pk)))
            downloaded += 1
    return downloaded


def feed_path(raw_dir: Path, game_pk: int) -> Path:
    return raw_dir / "feed" / f"{game_pk}.json"


def read(raw_dir: Path, game_pk: int) -> list[dict[str, Any]]:
    """Return a feed's plate appearances, in order."""
    return json.loads(feed_path(raw_dir, game_pk).read_bytes())["liveData"]["plays"]["allPlays"]


def pitches(game_pk: int, plays: list[dict[str, Any]]) -> list[Pitch]:
    """Return one row per pitch, under Saber's column names."""
    rows = []
    for play in plays:
        for event in play["playEvents"]:
            if not event["isPitch"]:
                continue
            data, hit = event.get("pitchData", {}), event.get("hitData", {})
            where = data.get("coordinates", {})
            rows.append(
                {
                    "game_pk": game_pk,
                    "at_bat_number": play["about"]["atBatIndex"] + 1,
                    "pitch_number": event["pitchNumber"],
                    "pitch_type": event["details"].get("type", {}).get("code"),
                    "pitch_speed": data.get("startSpeed"),
                    "spin_rate": data.get("breaks", {}).get("spinRate"),
                    "extension_feet": data.get("extension"),
                    "plate_x_feet": where.get("pX"),
                    "plate_z_feet": where.get("pZ"),
                    "exit_velocity": hit.get("launchSpeed"),
                    "launch_angle": hit.get("launchAngle"),
                    "hit_distance_feet": hit.get("totalDistance"),
                }
            )
    return rows


def appearances(game_pk: int, plays: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return one row per finished plate appearance, with the situation when it began.

    The runners come from the end of the play before; outs from the play before in the same half
    inning. A half inning starts empty, apart from extra innings' runner on second, so the first
    plate appearance of an extra half inning is marked as unknown.
    """
    rows, before = [], None
    for play in plays:
        about, matchup = play["about"], play["matchup"]
        half = (about["inning"], about["isTopInning"])
        first = before is None or before["half"] != half
        rows.append(
            {
                "game_pk": game_pk,
                "at_bat_number": about["atBatIndex"] + 1,
                "event": play["result"].get("eventType"),
                "bases": HITS.get(play["result"].get("eventType"), 0),
                "outs_before": 0 if first else before["outs"],
                "bases_before": "---" if first else before["bases"],
                "is_known": not (first and about["inning"] > 9),
            }
        )
        before = {
            "half": half,
            "outs": play["count"]["outs"],
            "bases": "".join(
                str(n) if f"postOn{base}" in matchup else "-"
                for n, base in enumerate(("First", "Second", "Third"), 1)
            ),
        }
    return rows


def compare_pitches(con: duckdb.DuckDBPyConnection, rows: list[Pitch]) -> dict[str, int]:
    """Compare feed pitches with staging.savant_pitches: pitches in each, then fields that differ.

    `con` may be read-only. A field differs when only one side is blank, or when the two are
    further apart than rounding explains.
    """
    fields = [name for name in rows[0] if name not in PITCH_KEYS]
    marks = f"({', '.join('?' * len(rows[0]))})"
    feed = f"""
        with feed as (
            select * from (values {", ".join([marks] * len(rows))}) as t ({", ".join(rows[0])})
        ),
        savant as (
            select * from staging.savant_pitches where game_pk in (select game_pk from feed)
        )
    """
    values = [value for row in rows for value in row.values()]
    join = f"join savant as s using ({', '.join(PITCH_KEYS)})"
    counts = con.execute(
        f"""{feed}
        select count(*),
            count(*) filter (where s.game_id is null), count(*) filter (where f.is_feed is null)
        from (select *, true as is_feed from feed) as f full {join}
        """,
        values,
    ).fetchone()
    differs = ", ".join(f"count(*) filter (where {_differs(field)})" for field in fields)
    fields_row = con.execute(f"{feed} select {differs} from feed as f inner {join}", values)
    names = ("pitches", "only_feed", "only_savant", *fields)
    return dict(zip(names, (*counts, *fields_row.fetchone()), strict=True))


def _differs(field: str) -> str:
    if field == "pitch_type":
        return "f.pitch_type is distinct from s.pitch_type"
    return (
        f"(f.{field} is null) <> (s.{field} is null) "
        f"or abs(f.{field} - s.{field}) > {ROUNDING.get(field, 0.11)}"
    )
