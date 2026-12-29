"""`saber ratings`: rated answers from made-up chats, printed as Markdown."""

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from saber.agent.loop import Step, Usage
from saber.app import history
from saber.cli import main

PACIFIC = timezone(timedelta(hours=-8))


def at(day: int) -> datetime:
    return datetime(2026, 12, day, 12, tzinfo=PACIFIC)


def turn(question: str, rating: str | None = None, day: int = 1, reason: str = "") -> dict:
    sql = f"select '{question}'"
    return {
        "question": question,
        "text": f"Answer to: {question}\n\n| team | wins |",
        "steps": [Step("run_sql", {"query": sql}, ok=True, summary="1 row(s)", sql=sql)],
        "usage": Usage(),
        "model": "made-up-model",
        "feedback": history.make_feedback(rating, reason, at(day)),
    }


@pytest.fixture
def chats(monkeypatch, tmp_path) -> Path:
    monkeypatch.setenv("SABER_DATA_DIR", str(tmp_path))
    return tmp_path / "chats"


def save(chat_id: str, *turns: dict) -> None:
    history.save_chat(chat_id, list(turns), [], created=at(1), updated=at(1))


def ratings(capsys, *options: str) -> str:
    assert main(["ratings", *options]) == 0
    return capsys.readouterr().out


def headings(output: str) -> list[str]:
    return [line for line in output.splitlines() if line.startswith("## ")]


def save_three() -> None:
    save("a", turn("Old down?", "down", 2, "Wrong\nteam"), turn("Unrated?"))
    save("b", turn("Up?", "up", 5), turn("New down?", "down", 4))


def test_not_helpful_comes_first_then_newest_first_after_a_count(chats, capsys):
    save_three()
    output = ratings(capsys)
    assert output.startswith("3 rated answers: 1 helpful, 2 not helpful.\n")
    assert headings(output) == [
        "## 1. Not helpful, 2026-12-04",
        "## 2. Not helpful, 2026-12-02",
        "## 3. Helpful, 2026-12-05",
    ]
    assert "Unrated?" not in output


def test_an_entry_has_what_is_needed_to_look_into_it(chats, capsys):
    save("chat-1", turn("Best AL team?"), turn("And the NL?", "down", 2, "Wrong\nteam"))
    output = ratings(capsys)
    assert "**Reason:** Wrong team" in output
    assert "**Earlier questions in this chat:**\n\n- Best AL team?" in output
    assert "**Question:** And the NL?" in output
    assert "> Answer to: And the NL?\n>\n> | team | wins |" in output
    assert "1. Searched the stats tables: 1 row(s)" in output
    assert "```sql\nselect 'And the NL?'\n```" in output
    assert "Model: made-up-model · Chat: chat-1" in output


def test_only_a_not_helpful_answer_shows_a_reason(chats, capsys):
    save("a", turn("Down?", "down"))
    assert "No reason given" in ratings(capsys)
    save("a", turn("Up?", "up", 1, "kept from an earlier thumbs down"))
    output = ratings(capsys)
    assert "eason" not in output and "kept from" not in output


def test_ratings_in_deleted_chats_are_listed_and_marked(chats, capsys):
    save("a", turn("Gone?", "down"))
    history.delete_chat("a")
    assert headings(ratings(capsys)) == ["## 1. Not helpful, 2026-12-01 (chat deleted)"]


def test_a_cleared_rating_is_left_out(chats, capsys):
    save("a", turn("Cleared?", None, 1, "Wrong team"), turn("Rated?", "up"))
    output = ratings(capsys)
    assert output.startswith("1 rated answer: 1 helpful, 0 not helpful.")
    assert "Wrong team" not in output


def test_filters_by_rating_date_and_limit(chats, capsys):
    save_three()
    down = ratings(capsys, "--rating", "down")
    assert down.startswith("2 rated answers, all not helpful.") and len(headings(down)) == 2
    assert headings(ratings(capsys, "--rating", "up")) == ["## 1. Helpful, 2026-12-05"]
    since = headings(ratings(capsys, "--since", "2026-12-04"))
    assert since == ["## 1. Not helpful, 2026-12-04", "## 2. Helpful, 2026-12-05"]
    limited = ratings(capsys, "--limit", "1")
    assert limited.startswith("3 rated answers") and len(headings(limited)) == 1
    assert "2 more not shown." in limited
    assert "not shown" not in ratings(capsys, "--limit", "3")


def test_empty_messages(chats, capsys):
    assert ratings(capsys) == "No rated answers yet. Rate an answer in the Ask tab first.\n"
    assert not chats.exists()  # it only reads
    save("a", turn("Up?", "up"))
    assert ratings(capsys, "--rating", "down") == "No ratings match.\n"


def test_a_file_that_cant_be_read_is_skipped_and_counted_last(chats, capsys):
    save("a", turn("Up?", "up"))
    (chats / "broken.json").write_text("{not json", encoding="utf-8")
    (chats / "list.json").write_text(json.dumps([]), encoding="utf-8")
    output = ratings(capsys)
    assert len(headings(output)) == 1
    assert output.splitlines()[-1] == "Skipped 2 chat files that couldn't be read."


@pytest.mark.parametrize(
    ("option", "value", "message"),
    [
        ("--since", "yesterday", "isn't a date like 2026-12-29"),
        ("--rating", "sideways", "choose from"),
        ("--limit", "0", "isn't a whole number of 1 or more"),
    ],
)
def test_a_wrong_option_gets_a_plain_message(chats, capsys, option, value, message):
    with pytest.raises(SystemExit):
        main(["ratings", option, value])
    assert message in capsys.readouterr().err


def test_accents_and_symbols_print_when_the_output_is_piped(chats):
    # On Windows, piped output defaults to cp1252, which has no "≥" and fails on it.
    save("a", turn("Did José Ramírez hit ≥ 30?", "up"))
    result = subprocess.run(
        [sys.executable, "-m", "saber.cli", "ratings"],
        capture_output=True,
        env=os.environ | {"PYTHONIOENCODING": "cp1252"},
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "**Question:** Did José Ramírez hit ≥ 30?" in result.stdout.decode("utf-8")
