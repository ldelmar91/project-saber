# Project Brief: Baseball Analytics Platform

_Version 2, Dec 13, 2026. Starting context for every future session. Update it when a decision changes._

## Why this exists
A personal learning project for building effectively with AI (Claude Code). It is a small working version of the "context layer" thesis: data plus deterministic code plus context, combined by an agent that recommends while a human decides. The goal is learning, not polish. Budget: about 40 hours over the 2026 holidays for the MVP, then an ongoing project.

## Problem statement
Public baseball data is rich but scattered, and answering even simple questions "as of" a point in a season takes a reliable data foundation plus a trustworthy way to ask. Build a local platform that replays the 2025 season day by day and answers questions through tested metrics and an agent grounded in a context library.

## MVP goals
1. Replay 2025 one day at a time, with no future data leaking in.
2. Standings, leaderboards and standard player and team stats (the kind on a baseball card, such as AVG, OBP, SLG and ERA) that are correct for any date up to the clock.
3. A chat agent that answers questions with visible SQL and stated assumptions, measured on a golden set.
4. Learn the practices: idempotent ingestion, layered modeling, tests, context engineering, evals.

**Non-goals (MVP):** Statcast, advanced stats (WAR, OPS+, ERA+, FIP, wOBA), player fielding stats, predictions or the scout, deployment, live current-season data, multiple seasons, user accounts, a cloud warehouse, ML models, point-in-time league constants, dbt.

## Definition of done
- One command backfills the season's raw data; one command advances the sim clock.
- The dashboard shows standings and leaders for any date up to the clock, plus a Mariners page.
- Final-day standings reconcile to official 2025 standings.
- Full-season team and player stats reconcile to the Lahman database, with every difference explained.
- The chat agent answers at least ~80% of a 15–20 question golden set correctly.
- Tests pass; the README explains how to run it and how it works; no secrets or raw MLB data in the repo.

## Architecture
MLB Stats API → ingest script caches each day's raw JSON locally (gitignored) → DuckDB raw tables → SQL staging and analytics layers → Tier 1 metrics → Streamlit app (dashboard + chat).
- **Sim clock:** a `sim_state` table holds the current date. "Advance" loads days up to the new date, so the database never contains the future.
- **Agent, two tiers:** Tier 1 tools run tested metric SQL (standings, leaderboards, player stats). Tier 2 writes read-only SQL against the analytics layer only, guided by the context library. SQL is always shown; assumptions are stated; it asks when a term is undefined.
- **Context library (markdown in the repo):** schema docs, glossary and business rules ("slump," "qualified"), metric definitions, worked question-to-SQL examples, agent instructions. Good logic from chats gets promoted into the library with human approval.
- **Built to go live later:** nothing hardcodes "today"; everything reads the clock. Ingestion is idempotent per date and can reload a lookback window of recent days, because live data gets corrected after the fact.
- **Lahman:** if loaded, standalone and seasons through 2024 only (2025 totals would be future data during replay). Its 2025 totals are used only by a validation test that reads them from a file outside the database.

## Key decisions
| Decision | Choice | Why / alternative |
|---|---|---|
| Database | DuckDB | Single file, no server, columnar, Snowflake-like SQL. Postgres needs a server; cloud warehouse adds cost. |
| Dashboard | Streamlit | Pure Python, built-in chat widgets, free hosting later. Evidence is SQL-friendly but weak for chat. |
| Replay | Replay the ingestion | Exercises incremental, idempotent loading and makes leakage structurally impossible. |
| Agent | Own loop with the Anthropic Python SDK tool runner | Learn how agents work; Sonnet 5.5 default, compare Haiku 5.5 on the golden set. |
| Source | MLB Stats API (Retrosheet not needed for 2025; revisit for later seasons) | Real API ingestion, daily grain. |
| Transforms | Plain SQL files run by Python | dbt moves to Next as its own milestone. |
| Scheduling | CLI "advance" command | Cron or GitHub Actions arrive with deployment. |
| Stat validation | Lahman 2025 totals, checked in M2 before the dashboard | Free download, no scraping. Baseball Reference restricts automated access, so use it only for a few lookups by hand. |

## Data sources and terms (checked Dec 10, 2026)
- **MLB Stats API / Baseball Savant:** MLBAM notice allows individual, non-commercial, non-bulk use. Cache, rate-limit, never commit or redistribute raw data.
- **Lahman:** CC BY-SA 3.0, through 2025. Attribute it.
- **Retrosheet:** free for any use with its attribution statement.

## Risks
MLB "non-bulk" terms (plan B: Retrosheet) · time overrun (milestones that each run end to end; cut dashboard polish first) · data edge cases like doubleheaders, postponements and trades (reconciliation tests) · validation taking over the schedule (fixed list of checks in the design doc; stop when they pass) · player IDs across sources (match by name and team for validation; Chadwick register in Next) · agent accuracy and API cost (golden set, visible SQL, Console spend limit).

## Milestones (MVP)
M0 repo, env and CLAUDE.md · M1 ingestion and raw cache · M2 sim clock, full-season load, staging/analytics models, season stats, validation, then replay · M3 leaderboards, remaining Tier 1 metrics and dashboard · M4 agent and context library · M5 golden-set eval and README.

## Roadmap
**Next:** Statcast and expected stats (xwOBA, barrel rate, "luck gap") · FanGraphs-style advanced stats (wOBA, FIP, OPS+, ERA+, WAR) · buy-low/sell-high scout as a nightly job, recommendation ledger, eval against the next 14 days vs a naive baseline · deploy (chat local or password-protected) · CI · token cost tracking · dbt · Lahman ID crosswalk.
**Later:** live 2027 season (the nightly run on a real schedule) · Mariners daily briefing · point-in-time league constants · orchestrator · Databricks or Snowflake port · retrieval over articles · multi-season replay.

## Tooling plan
- **Context lives in files, not chat:** CLAUDE.md (how to work in the repo), this brief (what and why), PROGRESS.md (done, next, open questions; updated and committed at the end of every session), plus `.claude/` and `.mcp.json`.
- **Desktop app:** design sessions, the detailed design doc and repo setup (M0).
- **Switch to VS Code at M1,** when you start reading Python, exploring data in notebooks and debugging. Seeing diffs and files side by side matters most there.
- **Back to the desktop app for M3 dashboard work** (browser preview lets Claude see the app), and for parallel work in separate git worktrees.
- **One tool edits the same files at a time.** Parallel work gets its own worktree and branch.
- **Cost:** Pro plan; Sonnet as the default Claude Code model, Opus for design and hard debugging; fresh session per task; never load raw data files into context. The app's chatbot uses the Claude API, billed separately, with a Console spend limit.
- **Never commit secrets:** API key in a gitignored `.env`.
