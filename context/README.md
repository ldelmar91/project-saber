# Context library

Markdown that grounds the chat agent (M4). The agent's system prompt is assembled from these files, so improving answers means editing markdown here, with human review in a PR.

Planned files:
| File | Contents |
|---|---|
| `schema.md` | Every `analytics.*` table and column, with grain and keys |
| `glossary.md` | Business terms and rules: "qualified", "slump", "last 10", "this season", and which source owns each stat |
| `metrics.md` | Tier 1 metric definitions and formulas |
| `examples.md` | Worked question → SQL pairs |
| `agent.md` | Agent instructions: show SQL, state assumptions, ask on undefined terms |

Rule: logic discovered in a chat gets promoted here only after a human approves it.
