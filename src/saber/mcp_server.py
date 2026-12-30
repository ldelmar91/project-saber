"""Saber as a Claude connector: a local MCP server over the agent's own tools (design doc §9).

MCP (Model Context Protocol) is a standard way for an AI app to call another program's tools.
The app starts this program and talks to it through standard input and output, so nothing listens
on the network. The app's own model does the thinking: this module never calls the Claude API.

It offers every tool in saber.agent.tools through `call_tool`, plus `guide`, which returns the
context library one file at a time because the whole of it is too long for the instructions an
app reads at the start. `saber mcp` runs it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import anyio
import anyio.to_thread
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from saber import __version__
from saber.agent import tools
from saber.agent.prompt import CONTEXT_DIR, REFERENCE_FILES, text_after_rule

# Claude Code saves a longer text result to a file unless the tool asks for more room.
RESULT_LIMIT = {"anthropic/maxResultSizeChars": 200_000}
READ_ONLY = types.ToolAnnotations(read_only_hint=True, open_world_hint=False)
TOPICS = ("rules", *(name.removesuffix(".md") for name in REFERENCE_FILES))
GUIDE = types.Tool(
    name="guide",
    description=(
        "Read Saber's own guide, one topic at a time. Read `rules` before your first answer. "
        "rules: how to answer, what every answer includes and what to decline. "
        "glossary: what each stat and term means and what counts as good. "
        "metrics: formulas, standard minimums, and rules for comparing periods and pitches. "
        "schema: every analytics table and column, with how they join. "
        "examples: worked queries. Read schema and examples before using run_sql."
    ),
    input_schema=tools.schema({"topic": {"type": "string", "enum": list(TOPICS)}}, ["topic"]),
    annotations=READ_ONLY,
    _meta=RESULT_LIMIT,
)


def instructions() -> str:
    """What the app tells its model about Saber: context/connector.md after its `---` line."""
    return text_after_rule(CONTEXT_DIR / "connector.md")


def read_guide(topic: Any) -> str:
    """One topic of the context library, word for word. Raises ToolError for any other topic."""
    if topic not in TOPICS:
        raise tools.ToolError(f"topic must be one of {list(TOPICS)}.")
    if topic == "rules":
        return text_after_rule(CONTEXT_DIR / "agent.md")
    return (CONTEXT_DIR / f"{topic}.md").read_text(encoding="utf-8").strip()


def tool_list() -> list[types.Tool]:
    """`guide`, then the agent's tools with the same names, descriptions and schemas."""
    return [GUIDE] + [
        types.Tool(
            name=tool.name,
            description=tool.description,
            input_schema=tool.input_schema,
            annotations=READ_ONLY,
            _meta=RESULT_LIMIT,
        )
        for tool in tools.TOOLS
    ]


def run_tool(db_path: Path | str, name: str, arguments: dict[str, Any]) -> types.CallToolResult:
    """Run one tool. A failure becomes a result the model can read and act on, as in the loop."""
    try:
        if name == GUIDE.name:
            text = read_guide(arguments.get("topic"))
        else:
            result = tools.call_tool(db_path, name, arguments)
            text = json.dumps(result, ensure_ascii=False, default=str)
    except tools.ToolError as error:
        return text_result(str(error), is_error=True)
    except Exception as error:  # a bug or a locked database: tell the model, keep serving
        message = f"The tool failed unexpectedly: {type(error).__name__}: {error}"
        return text_result(message, is_error=True)
    return text_result(text)


def text_result(text: str, *, is_error: bool = False) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=text)], is_error=is_error
    )


def build_server(db_path: Path | str) -> Server:
    """The server, ready to run over any connection."""

    async def list_tools(_context: Any, _params: Any) -> types.ListToolsResult:
        return types.ListToolsResult(tools=tool_list())

    async def call(_context: Any, params: types.CallToolRequestParams) -> types.CallToolResult:
        # In a thread, so a slow query doesn't hold up the connection.
        return await anyio.to_thread.run_sync(
            run_tool, db_path, params.name, dict(params.arguments or {})
        )

    return Server(
        "saber",
        version=__version__,
        title="Saber",
        instructions=instructions(),
        on_list_tools=list_tools,
        on_call_tool=call,
    )


def serve(db_path: Path | str) -> None:
    """Serve one app over standard input and output until it disconnects."""

    async def main() -> None:
        server = build_server(db_path)
        async with stdio_server() as (read_stream, write_stream):
            await server.run(read_stream, write_stream, server.create_initialization_options())

    anyio.run(main)
