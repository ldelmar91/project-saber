"""Check the raw cache for missing or inconsistent files, without using the network."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from saber.ingest.backfill import final_games, iter_days


@dataclass
class VerifyResult:
    days: int = 0
    games: int = 0
    problems: list[str] = field(default_factory=list)


def verify(
    raw_dir: Path, start: date, end: date, expected_games: int | None = None
) -> VerifyResult:
    """Check every schedule and boxscore file for start..end and collect the problems found.

    Pass expected_games when the true total for the range is known (the full season).
    """
    result = VerifyResult()
    seen: set[int] = set()
    for day in iter_days(start, end):
        schedule, problem = _read(raw_dir / "schedule" / f"{day.isoformat()}.json")
        if problem:
            result.problems.append(f"{day}: schedule {problem}")
            continue
        result.days += 1
        for game in final_games(schedule, day):
            game_pk = game["gamePk"]
            result.games += 1
            if game_pk in seen:
                result.problems.append(f"{day} game {game_pk}: counted more than once")
            seen.add(game_pk)
            boxscore, problem = _read(raw_dir / "boxscore" / f"{game_pk}.json")
            found = [f"boxscore {problem}"] if problem else check_game(game, boxscore)
            result.problems += [f"{day} game {game_pk}: {p}" for p in found]
    if expected_games is not None and result.games != expected_games:
        result.problems.append(f"expected {expected_games} final games, found {result.games}")
    return result


def check_game(game: dict[str, Any], boxscore: dict[str, Any]) -> list[str]:
    """Compare one boxscore with its schedule entry and with itself."""
    try:
        return list(_game_problems(game, boxscore))
    except (KeyError, TypeError) as exc:
        return [f"unexpected file structure ({type(exc).__name__}: {exc})"]


def _game_problems(game: dict[str, Any], boxscore: dict[str, Any]) -> Iterator[str]:
    score = {side: game["teams"][side]["score"] for side in ("away", "home")}
    winner = max(score, key=lambda side: score[side])
    if score["away"] == score["home"]:
        yield "final score is a tie"

    for side in ("away", "home"):
        team = boxscore["teams"][side]
        players = [p["stats"] for p in team["players"].values()]
        totals = team["teamStats"]["batting"]

        if team["team"]["id"] != game["teams"][side]["team"]["id"]:
            yield f"{side} team differs from the schedule"
        if totals["runs"] != score[side]:
            yield f"{side} runs: boxscore {totals['runs']}, schedule {score[side]}"
        for stat in ("runs", "hits"):
            player_sum = sum(p["batting"].get(stat, 0) for p in players)
            if player_sum != totals[stat]:
                yield f"{side} {stat}: players sum to {player_sum}, team total {totals[stat]}"

        # Exactly one winning pitcher, on the winning team, and one loser on the other.
        for decision, expected in (("wins", side == winner), ("losses", side != winner)):
            count = sum(p["pitching"].get(decision, 0) for p in players)
            if count != int(expected):
                yield f"{side} pitching {decision}: {count}, expected {int(expected)}"


def _read(path: Path) -> tuple[Any, str]:
    """Return (parsed JSON, "") or (None, what went wrong)."""
    try:
        return json.loads(path.read_bytes()), ""
    except FileNotFoundError:
        return None, "missing"
    except ValueError:
        return None, "is not valid JSON"
