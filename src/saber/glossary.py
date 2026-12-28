"""Read context/glossary.md: the one home of stat definitions.

The dashboard's tooltips and Glossary tab, and later the agent, get their text from here, so
the definitions people see and the ones the agent reads can't drift apart. Nothing else in
the code holds definition text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from saber.config import REPO_DIR

GLOSSARY_PATH = REPO_DIR / "context" / "glossary.md"
FIELD = re.compile(r"^- \*\*(?P<name>[^*]+):\*\* (?P<value>.+)$")
LINK = re.compile(r"\[(?P<text>[^\]]+)\]\((?P<file>[^)#]+)#(?P<anchor>[^)]+)\)")
FIELDS = {
    "Key": "keys",
    "Name": "name",
    "Means": "means",
    "Good": "good",
    "Better": "better",
    "Source": "source",
    "Also called": "also_called",
    "Formula": "formula",
    "Used by": "used_by",
}


@dataclass(frozen=True)
class Entry:
    """One glossary entry: a stat (with the column keys it covers) or a term."""

    label: str
    group: str
    keys: tuple[str, ...] = ()
    name: str = ""
    means: str = ""
    good: str = ""
    better: str = ""
    source: str = ""
    also_called: str = ""
    formula: str = ""
    used_by: str = ""
    extra: dict[str, str] = field(default_factory=dict, hash=False, compare=False)

    @property
    def agent_only(self) -> bool:
        return self.used_by == "agent"

    @property
    def formula_anchor(self) -> tuple[str, str] | None:
        """(file, anchor) of the Formula link, such as ("metrics.md", "standings")."""
        match = LINK.search(self.formula)
        return (match["file"], match["anchor"]) if match else None

    def tooltip(self) -> str:
        """The text a column header's tooltip shows: name, meaning and benchmark."""
        parts = [f"**{self.name or self.label}**", self.means]
        if self.good:
            parts.append(f"Good: {self.good}")
        if self.better:
            parts.append(f"Better: {self.better}.")
        return "\n\n".join(part for part in parts if part)


def parse(text: str) -> list[Entry]:
    """Every `###` entry in the glossary's text, in order, with its `##` group."""
    entries: list[Entry] = []
    group, label, values = "", None, {}

    def finish() -> None:
        if label is not None:
            entries.append(_entry(label, group, values))

    for line in text.splitlines():
        if line.startswith("## "):
            finish()
            group, label, values = line[3:].strip(), None, {}
        elif line.startswith("### "):
            finish()
            label, values = line[4:].strip(), {}
        elif label is not None and (match := FIELD.match(line.strip())):
            values[match["name"]] = match["value"].strip()
    finish()
    return entries


def _entry(label: str, group: str, values: dict[str, str]) -> Entry:
    known = {FIELDS[name]: value for name, value in values.items() if name in FIELDS}
    extra = {name: value for name, value in values.items() if name not in FIELDS}
    keys = tuple(re.findall(r"`([^`]+)`", known.pop("keys", "")))
    return Entry(label=label, group=group, keys=keys, extra=extra, **known)


@cache
def entries(path: Path = GLOSSARY_PATH) -> tuple[Entry, ...]:
    """The glossary's entries (read once per process)."""
    return tuple(parse(path.read_text(encoding="utf-8")))


def by_key(path: Path = GLOSSARY_PATH) -> dict[str, Entry]:
    """Each column key's entry."""
    return {key: entry for entry in entries(path) for key in entry.keys}
