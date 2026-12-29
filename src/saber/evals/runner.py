"""Run the golden set: ask each question several times, check and judge, save, report.

A run is one JSON file in data/evals/ (gitignored, because answers hold stats). It is saved
after every answer and every grade, so a stopped run resumes without paying for an answer twice.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Any

from saber.agent.loop import Agent, describe_api_error
from saber.agent.prompt import system_prompt
from saber.app import history
from saber.config import get_settings
from saber.evals.golden import Question, missing_facts, reference_rows
from saber.evals.judge import JudgeError, JudgePaused, judge_answer

REPEATS = 3
WORKERS = 3
AGREEMENT_TARGET = 16 / 18
# Dollars per million tokens (input, output, cache read, cache write), checked Dec 28, 2026.
PRICES = {
    "claude-sonnet-5-5": (2.0, 10.0, 0.10, 2.5),
    "claude-sonnet-5-6": (2.0, 10.0, 0.10, 2.5),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),  # for prompts up to 100,000 tokens
}

Run = dict[str, Any]


def evals_dir() -> Path:
    """Where runs are saved: data/evals/, or under SABER_DATA_DIR when that is set."""
    return get_settings().data_dir / "evals"


def context_version() -> str:
    """A short fingerprint of the agent's instructions, so runs on different ones don't mix."""
    return hashlib.sha256(system_prompt().encode()).hexdigest()[:12]


def new_run(model: str, questions: list[Question], repeats: int = REPEATS) -> tuple[Path, Run]:
    """A new run and the file it will be saved in."""
    started = history.now()
    run = {
        "model": model,
        "context": context_version(),
        "started_at": started.isoformat(),
        "repeats": repeats,
        "questions": [q.id for q in questions],
        "answers": {},
    }
    return evals_dir() / f"{history.new_chat_id(started)}-{model}.json", run


def save_run(path: Path, run: Run) -> None:
    """Write the run to a temporary file, then rename it, so a crash can't leave half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(path)


def load_run(path: Path) -> Run:
    return json.loads(path.read_text(encoding="utf-8"))


def answer_keys(run: Run) -> list[tuple[str, str]]:
    """Every (key, question id) in the run: each question once, then again for each repeat."""
    return [(f"{qid}/{n}", qid) for n in range(1, run["repeats"] + 1) for qid in run["questions"]]


def unanswered(run: Run) -> int:
    """How many answers the run still needs from the API."""
    return sum(key not in run["answers"] for key, _ in answer_keys(run))


def execute(
    path: Path,
    run: Run,
    questions: list[Question],
    *,
    make_agent: Callable[[], Any] | None = None,
    judge: Callable[..., dict[str, Any]] = judge_answer,
    report: Callable[[str], None] = print,
) -> str | None:
    """Fill in the run's missing answers and grades. Returns why it stopped early, or None."""
    db_path = get_settings().db_path
    make_agent = make_agent or (lambda: Agent(db_path, model=run["model"]))
    by_id = {q.id: q for q in questions}
    references = {qid: reference_rows(db_path, qid) for qid in run["questions"]}
    lock = threading.Lock()
    stopped: list[str] = []

    def work(item: tuple[str, str]) -> None:
        key, question_id = item
        question, rows = by_id[question_id], references[question_id]
        record = run["answers"].get(key)
        if stopped or (record and record.get("grades")):
            return
        if record is None:
            try:
                record = ask_question(make_agent(), question)
            except Exception as error:  # an API failure would repeat, so stop the whole run
                stopped.append(describe_api_error(error))
                return
            record["missing_facts"] = missing_facts(question, rows, record["text"])
            with lock:
                run["answers"][key] = record
                save_run(path, run)
        if stopped:
            return
        try:
            grades = judge(question, rows, record["text"])
        except JudgePaused as error:
            stopped.append(f"Judging paused: {error}")
            return
        except JudgeError as error:  # this answer only; a resumed run tries it again
            report(f"  {key}: not graded, {error}")
            return
        with lock:
            record["grades"] = grades
            save_run(path, run)
        report(f"  {key}: {'right' if is_correct(record) else 'wrong'}")

    items = answer_keys(run)
    work(items[0])  # alone, so the rest reuse the prompt cache it writes
    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(work, items[1:]))
    return stopped[0] if stopped else None


def ask_question(agent: Any, question: Question) -> dict[str, Any]:
    """Ask every turn in one chat; keep the last answer and the usage of all of them."""
    messages: list[dict[str, Any]] = []
    usage: dict[str, int] = {}
    steps: list[dict[str, Any]] = []
    started = perf_counter()
    for turn in question.turns:
        answer = agent.ask(turn, messages)
        steps += [asdict(step) for step in answer.steps]
        for name, count in asdict(answer.usage).items():
            usage[name] = usage.get(name, 0) + count
    seconds = round(perf_counter() - started, 1)
    return {"text": answer.text, "steps": steps, "usage": usage, "seconds": seconds}


def is_correct(record: dict[str, Any]) -> bool:
    """Right facts and every must-have. Style never fails an answer."""
    return not record["missing_facts"] and all(g["pass"] for g in record["grades"]["must_have"])


def cost(run: Run) -> float | None:
    """What the run's answers cost at list prices, or None for a model with no price here."""
    if run["model"] not in PRICES:
        return None
    names = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")
    return sum(
        record["usage"].get(name, 0) * price / 1_000_000
        for record in run["answers"].values()
        for name, price in zip(names, PRICES[run["model"]], strict=True)
    )


def summarize(run: Run, questions: list[Question]) -> str:
    """The run's scores as text: each question, the totals, style, cost and what failed."""
    needed = run["repeats"] // 2 + 1
    lines, failures = [], []
    passed: dict[str, bool] = {}
    style: list[bool] = []
    chosen = [q for q in questions if q.id in run["questions"]]
    for question in chosen:
        records = [run["answers"].get(f"{question.id}/{n}") for n in range(1, run["repeats"] + 1)]
        graded = [r for r in records if r and r.get("grades")]
        right = sum(is_correct(r) for r in graded)
        passed[question.id] = right >= needed
        style += [g["pass"] for r in graded for g in r["grades"]["style"]]
        mark = "pass" if passed[question.id] else "FAIL"
        lines.append(f"  {mark}  {question.id}: {right} of {len(graded)} graded answers right")
        for number, record in enumerate(records, start=1):
            if record and record.get("grades") and not is_correct(record):
                why = [f"missing {fact}" for fact in record["missing_facts"]]
                why += [g["reason"] for g in record["grades"]["must_have"] if not g["pass"]]
                failures.append(f"  {question.id}/{number}: " + "; ".join(why))
    traps = [q.id for q in chosen if q.kind == "trap"]
    lines.append(f"Passed {sum(passed.values())} of {len(chosen)} questions")
    if traps:
        lines.append(f"Traps passed: {sum(passed[t] for t in traps)} of {len(traps)}")
    if style:
        lines.append(f"Style checks met: {100 * sum(style) / len(style):.0f}%")
    dollars = cost(run)
    if dollars is not None:
        lines.append(f"API cost of the answers: ${dollars:.2f} at list prices")
    if failures:
        lines += ["Why answers failed:", *failures]
    return "\n".join(lines)


def ungraded_by_owner(run: Run) -> list[tuple[str, str]]:
    """The first answer to each question that the owner hasn't graded yet."""
    return [
        (key, qid)
        for key, qid in answer_keys(run)
        if key.endswith("/1")
        and run["answers"].get(key, {}).get("grades")
        and "owner" not in run["answers"][key]
    ]


def agreement(run: Run) -> tuple[int, int, list[str]]:
    """How often the owner and the eval agree: (same, graded by owner, keys that differ)."""
    both = {k: r for k, r in run["answers"].items() if "owner" in r and r.get("grades")}
    differ = [key for key, record in both.items() if record["owner"] != is_correct(record)]
    return len(both) - len(differ), len(both), differ
