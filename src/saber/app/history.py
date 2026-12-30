"""Saved Ask chats: one JSON file per conversation under data/chats/ (gitignored).

Each file holds what the Ask tab shows (the questions, replies, steps, SQL, token use and any
rating, with its reason) and the API message history, so a reopened chat can take follow-ups.
Saved chats also let past answers be checked. Pure functions, so tests can check them without
Streamlit; dashboard.py draws the list.
"""

from __future__ import annotations

import json
import secrets
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from saber.agent.loop import Step, Usage
from saber.config import get_settings

FORMAT_VERSION = 1
TITLE_LENGTH = 60
LISTED = 20  # newest chats shown before "Show older chats"


def chats_dir() -> Path:
    """Where chats are saved: data/chats/, or under SABER_DATA_DIR when that is set."""
    return get_settings().data_dir / "chats"


def now() -> datetime:
    """The wall-clock time, with its UTC offset, for a chat's saved and updated times.

    This is the one place the app reads the clock. It is never used to pick data: "this
    season" still means the latest loaded season.
    """
    return datetime.now(UTC).astimezone()


def new_chat_id(created: datetime) -> str:
    """A file name that sorts by time and can't clash, such as 20261228-141503-a1b2c3."""
    return f"{created:%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"


def make_title(question: str) -> str:
    """The chat's title: its first question on one line, cut at a word to about 60 characters."""
    text = " ".join(question.split())
    if len(text) <= TITLE_LENGTH:
        return text
    cut = text[:TITLE_LENGTH].rsplit(" ", 1)[0] or text[:TITLE_LENGTH]
    return cut.rstrip(" ,.;:?!") + "…"


def to_json(value: Any) -> Any:
    """API messages as plain JSON: SDK content blocks become the dicts the API takes back."""
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json", exclude_none=True)
    if isinstance(value, dict):
        return {key: to_json(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [to_json(item) for item in value]
    return value


def make_feedback(rating: str | None, reason: str, rated: datetime) -> dict[str, Any] | None:
    """A rating of one answer, "up" or "down", as it is saved, with any reason typed for it.

    A cleared rating is None. Its reason is kept, so choosing thumbs down again brings it back;
    without a reason there is nothing to save. Use is_rated() to tell a rating from a cleared one.
    """
    if rating not in ("up", "down", None):
        raise ValueError(f"A rating is up or down, not {rating!r}")
    reason = reason.strip()
    if rating is None:
        return {"rating": None, "reason": reason} if reason else None
    feedback = {"rating": rating, "rated_at": rated.isoformat()}
    return feedback | {"reason": reason} if reason else feedback


def is_rated(feedback: dict[str, Any] | None) -> bool:
    """Whether saved feedback holds a rating. A cleared one may still hold its reason."""
    return bool(feedback and feedback.get("rating"))


def turn_to_json(turn: dict[str, Any]) -> dict[str, Any]:
    """One answered turn, with its Step and Usage objects as dicts."""
    return {
        "question": turn["question"],
        "text": turn["text"],
        "steps": [asdict(step) for step in turn["steps"]],
        "usage": asdict(turn["usage"]),
        "asked_at": turn.get("asked_at"),
        "model": turn.get("model"),
        "feedback": turn.get("feedback"),
    }


def turn_from_json(saved: dict[str, Any]) -> dict[str, Any]:
    """A saved turn as the Ask tab keeps it, with Step and Usage objects again."""
    return saved | {
        "steps": [Step(**step) for step in saved["steps"]],
        "usage": Usage(**saved["usage"]),
    }


def save_chat(
    chat_id: str,
    turns: list[dict[str, Any]],
    history: list[dict[str, Any]],
    *,
    created: datetime,
    updated: datetime,
    folder: Path | None = None,
) -> Path:
    """Write a chat's file. Turns that failed are left out: they never reached the history."""
    answered = [turn for turn in turns if "error" not in turn]
    folder = folder or chats_dir()
    folder.mkdir(parents=True, exist_ok=True)
    document = {
        "version": FORMAT_VERSION,
        "id": chat_id,
        "title": make_title(answered[0]["question"]) if answered else "",
        "created": created.isoformat(),
        "updated": updated.isoformat(),
        "turns": [turn_to_json(turn) for turn in answered],
        "history": to_json(history),
    }
    path = folder / f"{chat_id}.json"
    temporary = path.with_suffix(".tmp")  # write then rename, so a crash never half-writes
    temporary.write_text(
        json.dumps(document, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
    )
    temporary.replace(path)
    return path


def load_chat(chat_id: str, folder: Path | None = None) -> dict[str, Any]:
    """A saved chat: its id, title, times, turns (with Step and Usage objects) and history."""
    path = (folder or chats_dir()) / f"{chat_id}.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    return document | {
        "created": datetime.fromisoformat(document["created"]),
        "updated": datetime.fromisoformat(document["updated"]),
        "turns": [turn_from_json(turn) for turn in document["turns"]],
    }


def list_chats(folder: Path | None = None) -> list[dict[str, Any]]:
    """Every saved chat's id, title and last update, newest first. Unreadable files are skipped."""
    folder = folder or chats_dir()
    chats = []
    for path in folder.glob("*.json") if folder.exists() else []:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            chats.append(
                {
                    "id": document["id"],
                    "title": document["title"] or "(untitled)",
                    "updated": datetime.fromisoformat(document["updated"]),
                }
            )
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return sorted(chats, key=lambda chat: chat["updated"], reverse=True)


def list_ratings(folder: Path | None = None) -> tuple[list[dict[str, Any]], int]:
    """Every rated answer, newest first, and how many chat files couldn't be read.

    Chats in deleted/ are included and marked, because their ratings are still useful. Each
    rating has the answered turn and the questions asked before it in the same chat.
    """
    folder = folder or chats_dir()
    ratings, unreadable = [], 0
    for place, deleted in ((folder, False), (folder / "deleted", True)):
        for path in place.glob("*.json") if place.exists() else []:
            try:
                turns = load_chat(path.stem, place)["turns"]
                found = [
                    {
                        "chat_id": path.stem,
                        "deleted": deleted,
                        "rating": turn["feedback"]["rating"],
                        "rated_at": datetime.fromisoformat(
                            turn["feedback"]["rated_at"]
                        ).astimezone(),
                        "reason": turn["feedback"].get("reason"),
                        "earlier": [before["question"] for before in turns[:number]],
                        "turn": turn,
                    }
                    for number, turn in enumerate(turns)
                    if is_rated(turn.get("feedback"))
                ]
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                unreadable += 1
                continue
            ratings += found
    return sorted(ratings, key=lambda rating: rating["rated_at"], reverse=True), unreadable


def delete_chat(chat_id: str, folder: Path | None = None) -> None:
    """Move a chat's file to data/chats/deleted/, so a slip can be undone by moving it back."""
    folder = folder or chats_dir()
    path = folder / f"{chat_id}.json"
    if not path.exists():
        return
    (folder / "deleted").mkdir(exist_ok=True)
    path.replace(folder / "deleted" / path.name)


def group_label(updated: datetime, today: date) -> str:
    """The heading a chat goes under: Today, Yesterday, Last 7 days or Earlier."""
    day = updated.astimezone().date()
    if day >= today:
        return "Today"
    if day == today - timedelta(days=1):
        return "Yesterday"
    if day >= today - timedelta(days=7):
        return "Last 7 days"
    return "Earlier"
