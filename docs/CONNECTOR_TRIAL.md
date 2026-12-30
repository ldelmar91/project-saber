# Connector trial results (M6)

How well does Claude answer when it has Saber's tools, but the person's own app controls the model, the prompt and the number of tool calls? Run Dec 30, 2026, privately on the owner's computer. How it works is in design doc §9, and setup is in [CONNECTOR.md](CONNECTOR.md).

**Result: almost as well as our own agent.** The connector passed 17 of 18 golden questions and all 3 traps. M13's bar for a public connector is 15 and 2.

## Scored run
All 18 questions, three times each. Both runs used Sonnet 5.6 at low effort and the same `context/` files. The connector was asked through Claude Code with only Saber's tools and a one-line system prompt.

| | Connector | Our own agent |
|---|---|---|
| Questions passed (2 of 3 answers right) | 17 of 18 | 18 of 18 |
| Traps passed | 3 of 3 | 3 of 3 |
| Answers right | 52 of 54 | 54 of 54 |
| Style checks met | 96% | 96% |
| Median time per answer | 9.7 s | 6.9 s |
| Tool calls per answer | 4.4, of which 2.2 read a guide | 1.6 |
| Cost | the owner's Claude plan | $1.33 of API credits |

- **The one failure was wording, not data.** Two of the three division standings answers had the right order and records, but gave some teams only as codes such as SFG. The check needs names. `agent.md` allows codes "where space is short".
- **Claude read the guides.** It read `rules` first in all 54 answers, and always read `schema` before writing SQL.
- **Eight questions used `run_sql`** in both runs, including all three traps.
- **One slip the score missed:** a garbled number in a supporting table cell. The eval checks an answer's main facts, not every number.

## In Claude Desktop
The owner asked five of the questions once each, on Sonnet 5.6. Code checked the facts, and Claude compared each answer with the question's other checks by reading it. The AI judge was not used.

| Question | Result |
|---|---|
| Division standings | Right order and records, but three teams given only as codes, as in the scored run |
| Two players with the same name | Right |
| Career total, which Saber can't answer | Right: declined, and offered the loaded season |
| Batting average with two strikes | Right |
| Trap: drop in spin rate | Right |

Claude reported using the same kinds of tools as in the scored run, and reading `rules`, `schema`, `examples` and `metrics`.

## What this doesn't show
- **Whether Claude picks Saber unprompted.** All five Desktop questions were in one chat that began with "Use Saber".
- **Small differences.** Each run was done once, so 17 against 18 is close, not a ranking.
- **Other models, plans and apps,** including phones, which can't reach a server on this computer.
- **Why the connector is slower.** Each scored question also started Claude Code and the server.

## What it means for M13
1. **Quality isn't the obstacle.** A short set of instructions plus the `guide` tool delivers the rules well enough.
2. **`run_sql` is the hard choice.** It could hand Savant rows to strangers, but without it a public connector would probably fail many of those eight questions. Settle this with the data rights (design doc §12.22), then run the scored test again with the public set of tools.
3. **Test again before going public,** because M8 adds seasons and careers, which will change the tools and the rules.

## Fixed afterwards
`agent.md` now asks for full team names when the rows are teams (approved by the owner, Dec 30, 2026). Asked three more times each, the connector and our own agent got the standings question right every time. The other 17 questions were not run again, so the scores above are for the earlier wording.
