"""Saved Ask chats: files, titles, the JSON form of steps and API messages, and listing."""

from datetime import date, datetime, timedelta, timezone

import pytest

from saber.agent.loop import Step, Usage
from saber.app import history

PACIFIC = timezone(timedelta(hours=-8))


def at(day: int, hour: int = 12) -> datetime:
    return datetime(2026, 12, day, hour, tzinfo=PACIFIC)


class FakeBlock:
    """Stands in for an SDK content block, which is a Pydantic model."""

    def model_dump(self, mode="python", exclude_none=False):
        assert mode == "json" and exclude_none
        return {"type": "text", "text": "Raleigh hit 60."}


def turn(question: str) -> dict:
    step = Step("run_sql", {"query": "select 1"}, ok=True, summary="1 row(s)", sql="select 1")
    usage = Usage(input_tokens=10, output_tokens=5, requests=1)
    return {"question": question, "text": "Answer", "steps": [step], "usage": usage}


def test_titles_are_the_first_question_on_one_line_cut_at_a_word():
    assert history.make_title("  Who led\nthe AL?  ") == "Who led the AL?"
    long = "Which American League team won the most one-run games after the All-Star break?"
    title = history.make_title(long)
    assert title.endswith("…") and len(title) <= history.TITLE_LENGTH + 1
    assert title == "Which American League team won the most one-run games after…"


def test_a_saved_chat_loads_back_with_steps_usage_and_plain_json_history(tmp_path):
    turns = [turn("First?"), {"question": "fail", "error": "network down"}]
    messages = [
        {"role": "user", "content": "First?"},
        {"role": "assistant", "content": [FakeBlock()]},
    ]
    history.save_chat("c1", turns, messages, created=at(1), updated=at(2), folder=tmp_path)
    saved = history.load_chat("c1", folder=tmp_path)
    assert saved["title"] == "First?"
    assert saved["created"] == at(1) and saved["updated"] == at(2)
    assert [t["question"] for t in saved["turns"]] == ["First?"]  # failed turns are left out
    assert saved["turns"][0]["steps"] == turn("First?")["steps"]
    assert saved["turns"][0]["usage"] == turn("First?")["usage"]
    assert saved["history"][1]["content"] == [{"type": "text", "text": "Raleigh hit 60."}]
    assert not list(tmp_path.glob("*.tmp"))


def test_a_rating_is_saved_with_its_answer(tmp_path):
    rated = turn("First?") | {"feedback": history.make_feedback("down", " Wrong team \n", at(2))}
    history.save_chat(
        "c1", [rated, turn("Second?")], [], created=at(1), updated=at(1), folder=tmp_path
    )
    first, second = history.load_chat("c1", folder=tmp_path)["turns"]
    assert first["feedback"] == {
        "rating": "down", "reason": "Wrong team", "rated_at": at(2).isoformat()
    }  # fmt: skip
    assert second["feedback"] is None


def test_only_a_thumbs_down_keeps_a_reason_and_other_ratings_are_refused():
    assert "reason" not in history.make_feedback("up", "left over", at(1))
    assert "reason" not in history.make_feedback("down", "  ", at(1))
    with pytest.raises(ValueError, match="up or down"):
        history.make_feedback("sideways", "", at(1))


def test_chats_are_listed_newest_first_and_unreadable_files_are_skipped(tmp_path):
    history.save_chat("old", [turn("Old?")], [], created=at(1), updated=at(1), folder=tmp_path)
    history.save_chat("new", [turn("New?")], [], created=at(1), updated=at(3), folder=tmp_path)
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    assert [chat["id"] for chat in history.list_chats(tmp_path)] == ["new", "old"]
    assert history.list_chats(tmp_path / "missing") == []


def test_deleting_moves_the_file_to_deleted(tmp_path):
    history.save_chat("c1", [turn("Q?")], [], created=at(1), updated=at(1), folder=tmp_path)
    history.delete_chat("c1", folder=tmp_path)
    history.delete_chat("c1", folder=tmp_path)  # a second click does nothing
    assert history.list_chats(tmp_path) == []
    assert (tmp_path / "deleted" / "c1.json").exists()


def test_chat_ids_sort_by_time_and_differ():
    first, second = history.new_chat_id(at(28, 14)), history.new_chat_id(at(28, 14))
    assert first.startswith("20261228-140000-") and first != second


def test_chats_group_under_today_yesterday_and_earlier():
    today = history.now().date()
    noon = datetime(today.year, today.month, today.day, 12).astimezone()
    assert history.group_label(noon, today) == "Today"
    assert history.group_label(noon - timedelta(days=1), today) == "Yesterday"
    assert history.group_label(noon - timedelta(days=9), today) == "Earlier"
    assert history.group_label(noon, date(2000, 1, 1)) == "Today"
