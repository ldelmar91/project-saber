# Project Brief: Baseball Analytics Platform

_Version 4, Dec 14, 2026. Starting context for every future session. Update it when a decision changes._

## Why this exists
A personal learning project for building effectively with AI (Claude Code). It is a small working version of the "context layer" thesis: data plus deterministic code plus context, combined by an agent that recommends while a human decides. The goal is learning, not polish. Budget: about 40 hours over the 2026 holidays for the MVP, then an ongoing project.

## Problem statement
Public baseball data is rich but scattered, and exploring it usually means knowing both where the data lives and how to query it. Build a local warehouse of game-by-game data for baseball's expansion era (1961 on) and an agent you can chat with to explore it, grounded in tested metrics and a context library.

## MVP goals
1. A DuckDB warehouse of Retrosheet regular-season game data: player batting and pitching lines, team lines and game results. Prove it on one season, then extend the history.
2. Standings, leaderboards and standard player and team stats (the kind on a baseball card, such as AVG, OBP, SLG and ERA) for any loaded season, career or date range.
3. A chat agent that answers questions with visible SQL and stated assumptions, measured on a golden set.
4. Learn the practices: idempotent ingestion, layered modeling, tests, context engineering, evals.

**Non-goals (MVP):** play-by-play and situational stats, Statcast, advanced stats (WAR, OPS+, ERA+, FIP, wOBA), player fielding stats, postseason games, seasons before 1961, salaries and awards, Lahman, season replay, predictions or the scout, deployment, live current-season data, user accounts, a cloud warehouse, ML models, league constants, dbt.

## Definition of done
- One command fetches a season's data and one command loads it; running either twice changes nothing.
- The 2025 trial is measured and the history range is decided. Every season in that range is loaded and passes the internal checks.
- 2025 team and player totals reconcile to the cached MLB Stats API games, with every difference explained.
- A fixed list of 10–15 totals looked up by hand on Baseball Reference, spread across the decades, matches or is explained.
- A small dashboard shows standings and leaders for any loaded season.
- The chat agent answers at least ~80% of a 15–20 question golden set correctly.
- Tests pass; the README explains how to run it and how it works; Retrosheet's attribution statement is in the README and the app; no secrets or raw data in the repo.

## Architecture
Retrosheet season files → fetch script caches them locally (gitignored) → DuckDB raw tables → SQL staging and analytics layers → Tier 1 metrics → Streamlit app (chat + small dashboard).
- **One source of stats:** every season and career total is added up from Retrosheet game lines. Season tables store those sums so the agent's SQL stays simple, and a test proves they equal the game lines. Team names, leagues and divisions come from a small hand-made table, because Retrosheet's files don't include leagues or divisions.
- **Known limits are visible:** some games have no box score, and careers that began before the first loaded season are incomplete. The warehouse records both, and the agent says so when an answer is affected.
- **Agent, two tiers:** Tier 1 tools run tested metric SQL (standings, leaderboards, player stats). Tier 2 writes read-only SQL against the analytics layer only, guided by the context library. SQL is always shown; assumptions are stated; it asks when a term is undefined.
- **Context library (markdown in the repo):** schema docs, glossary and business rules ("slump," "qualified"), metric definitions, worked question-to-SQL examples, agent instructions. Good logic from chats gets promoted into the library with human approval.
- **Built to go live later:** nothing hardcodes "today"; "this season" means the latest loaded season. After the MVP, the MLB Stats API supplies provisional rows for the season in progress, and Retrosheet replaces them once it publishes that season.
- **MLB Stats API:** the cached 2025 games are an independent check on the 2025 totals. They are loaded into a temporary database, never into the warehouse.

## Key decisions
| Decision | Choice | Why / alternative |
|---|---|---|
| Database | DuckDB | Single file, no server, columnar, Snowflake-like SQL. Postgres needs a server; cloud warehouse adds cost. |
| Chat and dashboard | Streamlit | Pure Python, built-in chat widgets, free hosting later. Evidence is SQL-friendly but weak for chat. |
| Replay | None in the MVP | Exploring past seasons doesn't need it. It returns with the scout, where hiding the future matters. |
| Agent | Own loop with the Anthropic Python SDK tool runner | Learn how agents work; Sonnet 5.5 default, compare Haiku 5.5 on the golden set. |
| Source of truth | Retrosheet game CSVs | Game-level data from 1961 through 2026 in one format, free for any use with attribution. The MLB Stats API costs about 2,400 requests per season and its terms say "non-bulk". Lahman has season totals only, so it would mostly repeat Retrosheet. |
| History | 1961 to 2026, regular season; start with 2025 only | 1961 starts the expansion era and the 162-game schedule. Measure one season's size and load time, then decide how far back to go. |
| Transforms | Plain SQL files run by Python | dbt is on the roadmap (Later) as its own milestone. |
| Season totals | Season tables for batting, pitching and teams, built from the game tables | Simpler, safer SQL for the agent. Game tables alone would mean re-adding game rows for every season question. |
| Transformation SQL | Write our own, using public Retrosheet projects as references | The best matches have restrictive or no licenses, or start from play-by-play files. |
| Scheduling | CLI commands run by hand | Cron or GitHub Actions arrive with live 2027 data. |
| Stat validation | 2025 against cached MLB Stats API games; every season against internal checks; a fixed list of hand lookups on Baseball Reference | Baseball Reference restricts automated access, so never script it. Checking every player season against Lahman would catch more, but adds a second source to maintain. |

## Data sources and terms (checked Dec 14, 2026)
- **Retrosheet:** free for any use, provided its attribution statement appears prominently. It makes no guarantee of accuracy. Season files are listed through 2026.
- **MLB Stats API:** MLBAM notice allows individual, non-commercial, non-bulk use. Cache, rate-limit, never commit or redistribute raw data. No new downloads in the MVP.
- **Baseball Reference:** restricts automated access. Look up spot checks by hand only.

## Risks
Retrosheet gaps or differences from official stats (internal checks, spot checks, visible limits) · the 2026 file being incomplete (check its game count; plan B: ask the owner whether to leave 2026 out or allow the MLB Stats API for that season, which changes hard rule 1) · full history too big or slow (measure 2025 first, then choose the range) · older seasons being messier than 2025 (check 1961 before finalizing the staging rules) · more data giving the agent more ways to be wrong (one source, few tables, golden set) · time overrun (milestones that each run end to end; cut dashboard polish first) · data edge cases like doubleheaders, suspended games, tiebreakers and trades (tests) · validation taking over the schedule (fixed list of checks in the design doc; stop when they pass) · agent accuracy and API cost (golden set, visible SQL, Console spend limit).

## Milestones (MVP)
M0 repo, env and CLAUDE.md · M1 MLB Stats API ingestion and raw cache · M2 Retrosheet warehouse: 2025 trial, 1961 check, staging/analytics models, season tables, validation, size decision, then the history load · M3 leaderboards, remaining Tier 1 metrics and a small dashboard · M4 agent and context library · M5 golden-set eval and README.

## Roadmap
**Next:** play-by-play and situational stats (runners in scoring position, platoon splits) · live 2027 season from the MLB Stats API, with player and game ID matching · Statcast and expected stats (xwOBA, barrel rate, "luck gap") · leading indicators, such as whether better contact quality comes before a hot streak · CI · token cost tracking.
**Later:** season replay with a sim clock, so predictions can be tested without seeing the future · buy-low/sell-high scout as a nightly job, recommendation ledger, eval against the next 14 days vs a naive baseline · FanGraphs-style advanced stats (wOBA, FIP, OPS+, ERA+, WAR) and league constants · seasons before 1961 · postseason · deploy (chat local or password-protected) · dbt · Mariners daily briefing · orchestrator · Databricks or Snowflake port · retrieval over articles.

## Tooling plan
- **Context lives in files, not chat:** CLAUDE.md (how to work in the repo), this brief (what and why), PROGRESS.md (done, next, open questions; updated and committed at the end of every session), plus `.claude/` and `.mcp.json`.
- **Desktop app:** design sessions, the detailed design doc and repo setup (M0).
- **Switch to VS Code at M1,** when you start reading Python, exploring data in notebooks and debugging. Seeing diffs and files side by side matters most there.
- **Back to the desktop app for M3 dashboard work** (browser preview lets Claude see the app), and for parallel work in separate git worktrees.
- **One tool edits the same files at a time.** Parallel work gets its own worktree and branch.
- **Cost:** Pro plan; Sonnet as the default Claude Code model, Opus for design and hard debugging; fresh session per task; never load raw data files into context. The app's chatbot uses the Claude API, billed separately, with a Console spend limit.
- **Never commit secrets:** API key in a gitignored `.env`.
