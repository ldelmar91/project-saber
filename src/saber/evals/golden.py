"""The golden questions, their reference results, and the check of an answer's facts.

Expected answers are never stored: each question's reference SQL runs against the warehouse.
"""

from __future__ import annotations

import re
import tomllib
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from saber.agent.sql_guard import connect_readonly, run_sql
from saber.config import REPO_DIR

EVALS_DIR = REPO_DIR / "evals"
NUMBER_WORDS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty"
).split()


@dataclass(frozen=True)
class Question:
    """One golden question; evals/golden.toml describes each field."""

    id: str
    kind: str
    turns: tuple[str, ...]
    facts: tuple[str, ...]
    must_have: tuple[str, ...]


def load_questions(path: Path = EVALS_DIR / "golden.toml") -> list[Question]:
    """Every golden question, in file order."""
    rows = tomllib.loads(path.read_text(encoding="utf-8"))["question"]
    return [
        Question(
            row["id"],
            row["kind"],
            tuple(row["turns"]),
            tuple(row["facts"]),
            tuple(row["must_have"]),
        )
        for row in rows
    ]


def reference_rows(db_path: Path | str, question_id: str) -> list[dict[str, Any]]:
    """The question's reference result, run through the agent's own SQL guard."""
    sql = (EVALS_DIR / "sql" / f"{question_id}.sql").read_text(encoding="utf-8")
    with connect_readonly(db_path) as con:
        result = run_sql(con, sql)
    return [dict(zip(result.columns, row, strict=True)) for row in result.rows]


def missing_facts(question: Question, rows: list[dict[str, Any]], answer: str) -> list[str]:
    """The reference facts the answer doesn't state, such as `home_runs: 60`."""
    text = plain_text(answer)
    return [
        f"{column}: {row[column]}"
        for row in rows
        for column in question.facts
        if not states(text, column, row[column])
    ]


def plain_text(text: str) -> str:
    """Lowercase, without accents or markdown emphasis, so José matches Jose."""
    letters = unicodedata.normalize("NFKD", text)
    letters = "".join(ch for ch in letters if not unicodedata.combining(ch))
    return re.sub(r"[*_`]", "", letters).lower().replace("’", "'")


def states(text: str, column: str, value: Any) -> bool:
    """Whether plain text states a value: a name as words, or a number as it may be written."""
    if isinstance(value, str) and not re.fullmatch(r"[\d.]+", value):
        names = [plain_text(value)]
        if column == "team_name":
            names.append(nickname(names[0]))
        return any(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text) for name in names)
    return any(
        re.search(rf"(?<![\w.,]){re.escape(form)}(?!\w|[.,]\d)", text)
        for form in number_forms(value)
    )


def nickname(team_name: str) -> str:
    """A team's nickname: "dodgers", or "red sox" for the names with two words."""
    words = team_name.split()
    return " ".join(words[-2:] if words[-1] in {"sox", "jays"} else words[-1:])


def number_forms(value: Any) -> set[str]:
    """Ways to write a number: 9 or nine; 0.5 as 0.500 or .500. Never a rounder number."""
    number = float(value)
    if number.is_integer() and isinstance(value, int):
        forms = {str(value)}
        if 0 <= value < len(NUMBER_WORDS):
            forms.add(NUMBER_WORDS[value])
        return forms
    forms = {f"{number:.{places}f}" for places in (1, 2, 3)}
    forms = {form for form in forms if float(form) == number}
    return forms | {form.removeprefix("0") for form in forms if form.startswith("0.")}
