# CLAUDE.md

How to work in this repo. The **what and why** is in `PROJECT_BRIEF.md`, the **how** is in `docs/DESIGN.md`, and the **current state** is in `PROGRESS.md`. Read PROGRESS.md at the start of every session.

## The owner
A Solutions Architect at a CDP who is fluent in SQL and data integration and new to AI-assisted development and Python tooling. Act as a senior engineer: explain new tools and terms the first time they come up, recommend rather than list options, and **ask before big decisions** (new dependencies, schema or layer changes, anything that changes the brief or design doc).

## Commands
```bash
uv sync                      # install / update deps from uv.lock
uv run pytest                # tests (skips @pytest.mark.data tests)
uv run pytest -m data        # tests that need a loaded database
uv run ruff format .         # format
uv run ruff check . --fix    # lint
uv run saber --help          # project CLI (status, fetch, load, transform, dashboard, ...)
uv run saber mcp             # serve the tools to a Claude app on this computer (docs/CONNECTOR.md)
uv run saber rehearse --season 2026   # replay a cached season day by day, compare with Retrosheet
uv run saber in-season --season 2026 --register 2026-07-01 --check   # build 2026 without Retrosheet or Lahman, then check it
uv run saber ratings         # rated Ask answers with reasons, for improving Saber (private: never commit the output)
```
Before committing: `uv run ruff format . && uv run ruff check . && uv run pytest` must pass. After changing `sql/` or a load, also run the `data-reviewer` agent.
Add dependencies with `uv add <pkg>` (or `uv add --dev <pkg>`), never pip. Commit `uv.lock`.

## Layout
- `src/saber/` Python package; `cli.py` is the `saber` entry point; `config.py` holds settings.
- `sql/{raw,staging,analytics,metrics}/` plain SQL, run in filename order. `rehearsal/` is only for `saber rehearse`. `metrics/` queries use DuckDB named parameters: they take `$start_date` and `$end_date`, or `$first_season` and `$last_season` when they read the season tables (`$season` for leaderboards). Season metrics read the `*_season_totals` tables, which follow `analytics.season_sources`; never choose between Lahman and Retrosheet in a metric. The advanced stats Saber calculates (hard rule 1) are the exception: they always read the Retrosheet tables.
- `reference/` small hand-made CSVs, such as ID matches that need a person. Never stats.
- `context/` agent context library (markdown). Changes need human approval. Stat definitions live only in `context/glossary.md`: the dashboard and the agent read it, and nothing repeats it.
- `tests/` pytest with tiny hand-made fixtures. `evals/` golden set (M5): `golden.toml` and its reference SQL in `sql/`. Never use a golden question as a worked example in `context/`.
- `studies/` original analysis, one folder per study: plan, SQL, scripts, attempt log and report. Never data, per-player results or notebooks; those stay in `data/`.
- `docs/ideas/` one-page idea docs from `/brainstorm`; `docs/plans/` build plans from `/replan`, split into session-sized tasks. Both are public.
- `data/` gitignored raw cache, `saber.duckdb` and saved Ask chats (`data/chats/`, never committed).

## Hard rules
1. **Every stat has one named source** (design doc §4): Lahman for season totals (falling back to Retrosheet, per season, when Lahman does not cover it), Retrosheet for standings, games, plays and date ranges, Savant for tracking data. Saber calculates WAR (`pitcher_war` and `batter_war`) from Retrosheet and Savant; a player's total (`war`) adds the two. FanGraphs' WAR is only a check and is never shown. Saber calculates the other advanced stats (wOBA, wRC+, FIP, ISO, BABIP, BB%, K%, BB/K, WPA) from Retrosheet, for full seasons and date ranges alike, with FanGraphs' yearly constants and park factors where a formula needs them; FanGraphs' published values for those stats are checks, never answers. Other sources only check it. The MLB Stats API supplies stats only for a season Retrosheet hasn't published, labeled provisional (`docs/INGEST_DESIGN.md`). M8 proves this on 2026 in its own database; those numbers never reach the app. For other seasons its cached schedule only matches game IDs. Nothing hardcodes "today": "this season" means the latest loaded season, and the clock never chooses data: no `date.today()` or `datetime.now()` decides a season, date or filter. The one clock read is `saber.app.history.now()`, which timestamps saved chats; put any new timestamp through it. (ruff's `DTZ` rules flag naive `now()` and `today()`.)
2. **Never commit or paste raw data.** This repo is public. Nothing from `data/`, including files downloaded by hand, goes into git, and don't read raw JSON or the DB file into context. Inspect data with small `LIMIT`ed queries or `jq` on one file.
3. **Never commit secrets.** Keys live in `.env` (gitignored); document new vars in `.env.example`.
4. **Idempotent loads.** Loading a source and season twice gives the same result: delete those rows, then insert, in one transaction.
5. **Key games on Retrosheet's `gid`, and players on the Retrosheet ID in `dim_players`.** The one exception is a season in progress, which Retrosheet hasn't published: its games are keyed on `game_pk`, and a player with no Retrosheet ID gets a temporary `mlb:` ID (`docs/INGEST_DESIGN.md`). Never join on (date, teams) alone, because doubleheaders exist, or on player names. Savant's `game_pk` is matched to `gid` once, in `staging.game_crosswalk`. Join pitches to plays on (`game_id`, `play_number`), never on Savant's `at_bat_number`.
6. **Be polite to data sources:** cache-first, about 1 request per second, backoff on errors, generic User-Agent with no personal details. Scripts may fetch from Baseball Savant, FanGraphs and Baseball Reference, one request at a time, for private use only. Follow each site's `robots.txt`, including its crawl delay. If a site blocks the script (a 403, a CAPTCHA or a rate limit that persists), stop and get the file by hand; never disguise the script as a browser or work around the block.
7. Agent Tier 2 SQL is read-only, a single `SELECT`, and `analytics.*` only.

## Debugging
- Find the root cause before fixing. For a wrong number, trace back one layer at a time (metrics, analytics, staging, raw, cached file), comparing row counts and one known `gid` at each step.
- Usual suspects: `stattype` and `gametype` filters, blanks treated as zero, doubleheaders, join fan-out, unmatched IDs, traded players with several stints, and Savant files cut off at the row limit.

## Conventions
- SQL: lowercase keywords, snake_case, one model per file named `NN_<model>.sql`, CTEs over nested subqueries, and a header comment with grain and keys.
- Python 3.13, type hints, small functions, docstrings on public functions. Prefer the standard library; ask before adding a dependency.
- Every metric gets a test. Every bug fix gets a regression test.
- Branches: one task per branch; commit in small steps; open a PR for review. One tool edits files at a time; parallel work uses a git worktree.

## End of every session
Update `PROGRESS.md` (done, next, open questions, decisions) and commit it. If a decision changed, also update the brief or design doc.
