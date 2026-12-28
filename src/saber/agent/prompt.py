"""Assemble the agent's system prompt from the context library (design doc section 9).

The prompt is context/agent.md (only the text after its first `---` line, which is the part
written to the agent), then glossary.md, metrics.md, schema.md and examples.md, word for word,
in that order. Nothing in it changes between questions, so the API can cache it.
"""

from __future__ import annotations

from saber.config import REPO_DIR

CONTEXT_DIR = REPO_DIR / "context"
REFERENCE_FILES = ("glossary.md", "metrics.md", "schema.md", "examples.md")
SEPARATOR = "\n\n---\n\n"


def agent_instructions() -> str:
    """The part of agent.md written to the agent: everything after its first `---` line."""
    text = (CONTEXT_DIR / "agent.md").read_text(encoding="utf-8")
    lines = text.splitlines()
    if "---" not in lines:
        raise ValueError("context/agent.md needs a '---' line before the agent's instructions")
    return "\n".join(lines[lines.index("---") + 1 :]).strip()


def system_prompt() -> str:
    """agent.md's instructions, then each reference file whole, in a fixed order."""
    parts = [agent_instructions()]
    for name in REFERENCE_FILES:
        body = (CONTEXT_DIR / name).read_text(encoding="utf-8").strip()
        parts.append(f'<context_file name="{name}">\n{body}\n</context_file>')
    return SEPARATOR.join(parts)
