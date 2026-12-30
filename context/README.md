# Context library

Markdown that grounds the chat agent (M4). The agent's system prompt is assembled from these files, so improving answers means editing markdown here, with human review in a PR.

| File | Contents | Status |
|---|---|---|
| `agent.md` | Agent instructions: how to answer, what every answer includes, what to decline. Only the text after its first `---` line goes into the prompt | approved |
| `connector.md` | The short instructions a Claude app gets from the Claude connector. Only the text after its first `---` line is sent. The Ask tab doesn't read it | approved |
| `glossary.md` | What every stat and term means, with benchmarks, sources and other names. The one home of stat definitions: the dashboard and the agent both read it | approved |
| `metrics.md` | Tier 1 metric definitions, formulas and qualifying rules | approved |
| `schema.md` | Every `analytics.*` table and column, with grain, key, source and join rules | draft |
| `examples.md` | Worked question → SQL pairs for questions the Tier 1 tools can't answer | draft |

The system prompt is `agent.md`, then `glossary.md`, `metrics.md`, `schema.md` and `examples.md`, word for word, in that order (design doc §9).

The Claude connector sends `connector.md`, and its `guide` tool returns the other files one at a time ([docs/CONNECTOR.md](../docs/CONNECTOR.md)).

`tests/test_context.py` keeps `schema.md` in step with the database (every table and column listed) and runs every query in `examples.md`.

Rule: logic discovered in a chat gets promoted here only after a human approves it.
