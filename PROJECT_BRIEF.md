# Project Brief: Baseball Analytics Platform

_Version 15, Dec 31, 2026. Starting context for every future session. Update it when a decision changes._

## Why this exists
A personal learning project for building effectively with AI (Claude Code). It is a small working version of the "context layer" thesis: data plus deterministic code plus context, combined by an agent that recommends while a human decides. The MVP put learning ahead of polish. The next phase also aims for a finished site that runs beyond the owner's laptop, for people the owner invites. Budget: about 40 hours over the 2026 holidays for the MVP (done Dec 28, 2026), then an ongoing project that costs as close to nothing as possible to run.

## Problem statement
Public baseball data is rich but scattered, and exploring it usually means knowing both where the data lives and how to query it. Build a local warehouse that joins four public sources (season stats, game and play records, pitch tracking and advanced metrics) and an agent you can chat with to explore it, grounded in tested metrics and a context library. Prove it on the 2025 season (done), then extend it to 2015–2026 and share it as a website.

## MVP goals
1. A DuckDB warehouse of the 2025 regular season from four sources: Lahman (season stats), Retrosheet (games and plays), Baseball Savant (pitches and batted balls) and FanGraphs (WAR, and inputs and checks for the other advanced stats), with player and game IDs matched across them.
2. Standings, leaderboards and standard player and team stats (the kind on a baseball card, such as AVG, OBP, SLG and ERA) for the season or a date range, plus advanced stats that we calculate (wOBA, wRC+, FIP, ISO, BABIP, BB%, K%, BB/K, WPA and WAR), and basic Statcast measures such as exit velocity.
3. A chat agent that answers questions with visible SQL and stated assumptions, measured on a golden set.
4. Learn the practices: idempotent ingestion, layered modeling, tests, context engineering, evals.

**Non-goals (MVP):** seasons other than 2025, career totals, live data and the MLB Stats API, our own pitch models, postseason games, salaries and awards, season replay, predictions or the scout, deployment, user accounts, a cloud warehouse, ML models, dbt.

## Definition of done
- One command loads 2025 from the local cache for all four sources; running it twice changes nothing. Retrosheet, Savant and, where the site allows it, FanGraphs files are fetched by a command; Lahman, and any file a site won't give a script, is downloaded by hand, following a written checklist.
- Every stat has one named source, and the sources reconcile: Retrosheet game totals match Lahman season totals, and FanGraphs and Savant agree with them on shared counts such as home runs, with every difference explained. Our calculated advanced stats match FanGraphs' published 2025 values within the limits in design doc §10.
- Every 2025 player and game in Savant and FanGraphs is matched to the warehouse's IDs or listed as unmatched.
- Download size, load time, row counts and database size are recorded for each source, with an estimate for 2015 to 2025 and a decision on whether a local database is still enough.
- A small dashboard shows 2025 standings and leaders.
- The chat agent answers at least ~80% of a 15–20 question golden set correctly, including at least 2 of its 3 trap questions, where the obvious query runs but misleads.
- Tests pass; the README explains how to run it and how it works; the attribution each source requires is in the README and the app; no secrets or raw data in the repo.

## Next phase goals (approved Dec 29, 2026)
1. Seasons 2015 to 2026, with career season totals from Lahman's older years.
2. A working way to get data during a season as well as after it, proven on 2026 before 2027 needs it.
3. A website that replaces Streamlit, with career player pages, a season picker and charts, in the chat too.
4. An agent that improves from people's feedback, handles cause-and-effect questions honestly, and gives better answers than Google's AI Mode where Saber's data or context should matter.
5. An online version for people the owner invites, to learn how to build and run an application beyond one laptop. Strangers can't use the paid chat. It costs $0 a month if possible and never more than $5, and has a website, plus a connector for asking Saber questions from a person's own Claude account.
6. Original insights that aren't widely published, starting with why a hitter is slumping or improving: what changed in his swing decisions, contact and swing, and what is probably luck. This is an experiment: S1 decides whether it continues, and the goal is dropped if the approach score doesn't hold up.

**Non-goals (next phase):** making money, paid data feeds, open sign-up, postseason games, predictions (except odds attached to a player label, once they pass a test on a season not used to build them).

## Architecture
Files from four sources (scripted where the site allows it, otherwise downloaded by hand) → local cache (gitignored) → DuckDB raw tables → SQL staging and analytics layers → Tier 1 metrics → Streamlit app (chat + small dashboard).
- **One named source per stat:** Lahman for season totals (Retrosheet when Lahman has not covered a season yet), Retrosheet for standings, games, plays and date ranges, Savant for tracking data. We calculate the advanced stats, WAR included, from Retrosheet and Savant, with FanGraphs' constants and park factors where a formula needs them. When two sources hold the same number, one is the answer and the other is a check, so the agent never has two answers to choose from.
- **Shared IDs:** each source identifies players and games differently. `dim_players` and the game matching step hold the links, and every other table joins through them.
- **Known limits are visible:** only 2025 is loaded, so there are no career answers yet. Unmatched players and games are recorded, and the agent says so when an answer is affected.
- **Agent, two tiers:** Tier 1 tools run tested metric SQL (standings, leaderboards, player stats). Tier 2 writes read-only SQL against the analytics layer only, guided by the context library. SQL is always shown; assumptions are stated; it asks when a term is undefined.
- **Context library (markdown in the repo):** schema docs, glossary and business rules ("slump," "qualified"), metric definitions, worked question-to-SQL examples, agent instructions. Good logic from chats gets promoted into the library with human approval.
- **Built to grow:** nothing hardcodes "today" or 2025; "this season" means the latest loaded season. Adding a season means adding its files and running the same load.
- **MLB Stats API:** the source of games, lines and plays for a season Retrosheet hasn't published yet, labeled provisional. M8 proves this on 2026 in a separate database. For every other season it only matches game IDs.

## Key decisions
| Decision | Choice | Why / alternative |
|---|---|---|
| Database | DuckDB | Single file, no server, columnar, Snowflake-like SQL. Postgres needs a server; cloud warehouse adds cost. |
| Chat and dashboard | Streamlit for now; a website framework chosen in M9 replaces it | Streamlit suited the MVP: pure Python with built-in chat. Changed Dec 29, 2026: the owner wants a real website. Choosing before career pages and charts are built means building them once. The aim is a good site that is simple to maintain, not learning web development. |
| Replay | None in the MVP | Exploring past seasons doesn't need it. It returns with the scout, where hiding the future matters. |
| Agent | Own small loop on the Anthropic Python SDK | Learn how agents work, record every SQL statement and cap tool calls per question; Sonnet 5.6 default, chosen over Sonnet 5.5 and Haiku 5.5 on the golden set. The SDK's beta tool runner was the first plan. |
| Sources | Lahman, Retrosheet, Baseball Savant and FanGraphs, each with its own role | Together they cover seasons, games, pitches and advanced metrics. Retrosheet alone is simpler but has no tracking data or WAR. Savant and FanGraphs alone have no game results. |
| History | 2015 to 2026, loaded locally; Lahman season totals before 2015 for careers | 2015 is the first Statcast season. Changed Dec 29, 2026: history no longer waits for cloud hosting, because it fits locally and compressed copies of the files make a later move easy. Changed Dec 31, 2026: 2026 comes first, then 2024 back to 2015. |
| Running cost | Free first, $5 a month at most, and no subscription needed to keep the project alive | Saber earns nothing. One-time fees are fine. Code stays in git and the original files stay on a drive the owner keeps, so anything online can be rebuilt. |
| Claude connector | An extra way in, using MCP (a standard way for an AI app to call another program's tools). Private trial in M6, public in M13 | The person's own Claude plan pays for the model, not Saber's API credits. The website's chat stays, with a hard spending cap. Rejected: signing in with Claude on our site, which Anthropic doesn't permit for third-party apps, and asking people for an API key, which few fans have and which means handling their secrets. |
| Original analysis | Studies run in Claude Code and are published in `studies/`; Saber uses only what passes. SQL first, and a machine learning model only if it clearly beats the SQL | A generic AI can't copy an insight nobody has published. Similar approach stats exist (SEAGER, Process+), so the new part is testing whether approach changes before results do. |
| Season in progress | Designed in M7, built and proven on 2026 in M8, run live in M12 | Retrosheet and Lahman publish after the season, and the 2027 season may start late because of the lockout. M7 rehearses on 2025 and on 2026, which Lahman doesn't cover yet, so it has the same gap 2027 will have (owner, Dec 30, 2026). Changed Dec 31, 2026: building it moved ahead of the backfill, because 2027 has a deadline and older seasons don't. |
| FanGraphs' constants and park factors | Keep importing them; refresh on a schedule during a season | About 13 requests cover 2015 to 2026. Calculating our own is the backup if FanGraphs blocks us or its terms rule out public use. |
| Savant and FanGraphs access | Script, with a hand download as the fallback | Changed Dec 14, 2026: the owner chose to script private, low-volume pulls, because Savant for 2015 to 2025 would be at least 300 files by hand. MLB's terms prohibit automated scripts and FanGraphs supports only its member export, so the owner accepts the risk of losing access. Scripts never work around a block. |
| WAR | Calculate it ourselves, for any dates; FanGraphs' WAR only checks it | The study (`docs/WAR_STUDY.md`) came within 0.02 wins of FanGraphs on average for pitchers. Batters come within 0.05, using Savant's fielding. A player's total adds the two. FanGraphs' WAR is not shown. |
| Other advanced stats | Calculate wOBA, wRC+, FIP, ISO, BABIP, BB%, K%, BB/K and WPA from Retrosheet, for seasons and date ranges alike | Changed Dec 28, 2026: imported values can't be cut by date. FanGraphs' published values are the check. WPA needs our own win-expectancy table, so it comes close to FanGraphs' but doesn't match it exactly. |
| Transforms | Plain SQL files run by Python | dbt is on the roadmap (Later) as its own milestone. |
| Season totals | Lahman's season tables, checked against Retrosheet game totals; Retrosheet game totals for a season Lahman has not released | Simple, safe SQL for the agent, plus fielding, leagues and divisions. Lahman comes out months after a season, so Retrosheet fills the gap, chosen per season so one answer never mixes sources. |
| Transformation SQL | Write our own, translating openly licensed code where it helps and crediting it | This repo is public, so code is copied only from projects whose license allows it. Design doc §7 lists a starting point for each source. |
| Scheduling | CLI commands run by hand | Cron or GitHub Actions arrive with live data. |
| Stat validation | Sources checked against each other, plus a few hand lookups on Baseball Reference | Overlapping sources already give useful checks. Baseball Reference restricts automated access, so any script follows its `robots.txt` and stops if blocked. |

## Data sources and terms (checked Dec 14, 2026)
- **Lahman:** free yearly download from SABR covering 1871 to 2025 (released Jan 2, 2026). Its readme gives the license as Creative Commons Attribution-ShareAlike 3.0: any use is allowed with credit to SABR, and a published adaptation must carry the same license.
- **Retrosheet:** free for any use, provided its attribution statement appears prominently. It makes no guarantee of accuracy. Season files are listed through 2026.
- **Baseball Savant:** MLB's terms allow private, non-commercial use and prohibit automated scripts. The owner chose to script it anyway for private use (see Key decisions). Never commit or republish the data.
- **FanGraphs:** the only supported export is the one-click export for members. Its terms (section 17) say to access the service only through the interface it provides. Scraping and APIs are unsupported, and users of public scraping tools report being blocked since April 2026. Our script worked on Dec 14, 2026; use the member export if it is blocked. Never commit or republish the data.
- **Chadwick Register (player ID matching):** open license that requires attribution.
- **MLB Stats API (terms read Dec 30, 2026):** the notice in every response allows individual, non-commercial, non-bulk use. MLB's website terms (last updated March 11, 2025) also prohibit automated scripts, and they cover all of MLB Advanced Media's services. The owner decided on Dec 30, 2026 to script daily pulls anyway, because Saber is a personal project that will never make money. Never commit or republish the data.
- **Baseball Reference:** restricts automated access, and its `robots.txt` sets a 3-second crawl delay and closes some pages. A few spot checks are simplest by hand.

## Risks
Players or games that don't match across sources (match through shared IDs, list what fails) · two sources giving different answers (one named source per stat) · downloads being incomplete or cut off at Savant's row limit (checklist and row-count checks) · terms changing, or a site blocking our scripts or access (fall back to hand downloads; keep the local cache; Lahman and Retrosheet still work alone) · pitch data being larger or slower than expected (measure 2025 before adding years) · four sources delaying the chat agent (build in order; if time runs short, start M3 before Savant is finished) · time overrun (milestones that each run end to end; cut dashboard polish first) · data edge cases like doubleheaders, suspended games and trades (tests) · agent accuracy and API cost (golden set, visible SQL, Console spend limit) · MLB runs both Savant and the Stats API, so it could restrict both at once (keep our own copies) · public chat costs (hard limit) · older seasons being messier than 2025 (load 2026 first, then go back a year at a time) · a 2026 replay looking better than a live season, because its files already hold MLB's corrections (in 2027, compare each day's first download with later ones) · a public connector handing out restricted data (settle which tables, tools and stats are allowed first) · weaker connector answers, because the person's app controls the model, prompt and number of tool calls (private trial, golden set) · a study finding patterns in noise (written plan, attempt log, shuffle test, hitters and a season held back, separate reviewer) · approach saying nothing about what comes next (the report on what changed is still useful without odds).

## Milestones (MVP)
M0 repo, env and CLAUDE.md · M1 MLB Stats API ingestion and raw cache (done; unused until live data) · M2 the 2025 warehouse, in three steps: (a) Lahman and Retrosheet games, (b) Retrosheet plays and FanGraphs, (c) Savant and the size report · M3 leaderboards, remaining Tier 1 metrics and a small dashboard · M4 agent and context library, then calculated advanced stats for any dates, then our own WAR and pitch-level questions · M5 golden-set eval and README.

## Milestones (next phase)
| Milestone | Done when |
|---|---|
| M6 Quick wins | In Streamlit, answers can be rated up or down with a reason, ratings are saved with the chat, and standings have a line chart over time. Then a private connector trial on the owner's computer: Claude answers the 18 golden questions with Saber's tools, and the results are compared with our own agent's |
| S1 Approach study (2025) | A public report in `studies/approach/` says whether an approach score is stable, whether it explains results it hasn't seen, and whether labels beat a shuffled season. The owner decides at each of the three stages whether to go on |
| M7 Ingest design | Every input has a named source during and after a season, terms are checked, and a day-by-day 2025 rehearsal is compared with the warehouse |
| M8 History | **(a)** 2026 runs from in-season sources only and passes the checks in `docs/INGEST_DESIGN.md`. **(b)** Retrosheet replaces it, 2026 is in the app, and Lahman loads when released. **(c)** 2015 to 2026 load with one command and pass the validation checks, and career season totals work. 2026 is not used to explore or tune the approach score before S2 |
| S2 Approach test (2026) | The rules fixed in advance are tested once on 2026. Odds that pass may be shown; the rest are dropped |
| M9 Website decision | The same small page is built in two frameworks and the owner picks one |
| M10 New site, run locally | It replaces Streamlit, with new navigation, a season picker, career player pages and charts, and a "What changed?" report on hitters' pages if S1 supports it |
| M11 Harder questions | The golden set covers cause-and-effect questions, including why a hitter is slumping. Answers separate evidence from opinion. Saved chats are reviewed for new questions. The same questions are asked of Google's AI Mode and Saber, and the comparison is written up |
| M12 Daily updates | M8's pipeline runs on a schedule during the 2027 season, picks up corrections and shows how current it is |
| M13 Online version, by invitation | The site is online, and only invited people can use its capped live chat. The Claude connector is online beside it and gets at least 15 of the 18 golden questions and 2 of the 3 traps right. Together they stay within the cost limit and share only data their sources allow |

M9's research can start any time. M12 can move earlier once the 2027 season has a start date.

## Roadmap
**Next:** milestones M6 to M13, S1 and S2 above.
**Later:** platoon splits and runners in scoring position · CI · token cost tracking · our own run expectancy and wOBA weights, checked against FanGraphs · season replay with a sim clock, so predictions can be tested without seeing the future · buy-low/sell-high scout as a nightly job, recommendation ledger, eval against the next 14 days vs a naive baseline · play and pitch data before 2015 · postseason · dbt · Mariners daily briefing · orchestrator · retrieval over articles.
**Leaning, to decide in M13:** a login key the owner gives to each invited person (Dec 31, 2026). Compare one key per person, which can be switched off, with a free sign-in service. The hard spending cap stays either way.

## Tooling plan
- **Context lives in files, not chat:** CLAUDE.md (how to work in the repo), this brief (what and why), PROGRESS.md (done, next, open questions; updated and committed at the end of every session), plus `.claude/` and `.mcp.json`.
- **Desktop app:** design sessions, the detailed design doc and repo setup (M0).
- **Switch to VS Code at M1,** when you start reading Python, exploring data in notebooks and debugging. Seeing diffs and files side by side matters most there.
- **Back to the desktop app for M3 dashboard work** (browser preview lets Claude see the app), and for parallel work in separate git worktrees.
- **One tool edits the same files at a time.** Parallel work gets its own worktree and branch.
- **Cost:** Pro plan; Sonnet as the default Claude Code model, Opus for design and hard debugging; fresh session per task; never load raw data files into context. The app's chatbot uses the Claude API, billed separately, with a Console spend limit.
- **Never commit secrets:** API key in a gitignored `.env`.
