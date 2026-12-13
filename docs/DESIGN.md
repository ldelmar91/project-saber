# Design Doc: Project Saber (MVP)

_Version 2, Dec 13, 2026. Companion to [PROJECT_BRIEF.md](../PROJECT_BRIEF.md): the brief says **what and why**, this doc says **how**. Keep it short; update it when a design choice changes._

## 1. Goals recap
Replay the 2025 MLB regular season one day at a time, keep a DuckDB database that never contains the future, serve standings and leaders for any date up to the sim clock, and let a chat agent answer questions with visible SQL. See the brief for non-goals.

## 2. System overview

```
MLB Stats API ──► ingest (Python, rate-limited)
                    │  writes one JSON file per request
                    ▼
               data/raw/  (gitignored cache, never re-downloaded if present)
                    │  load: only dates <= sim clock
                    ▼
   DuckDB  raw.*  ──►  staging.*  ──►  analytics.*  ──►  metrics (Tier 1 SQL)
                                            ▲                  │
                                            │                  ▼
                               Tier 2 agent SQL        Streamlit dashboard + chat
                               (read-only, guided by context/)
```

Two separate steps keep things testable:
- **Fetch** (network → `data/raw/`): idempotent, safe to rerun, skips files already cached. Can run ahead of the clock because the cache is not the database.
- **Load** (`data/raw/` → DuckDB): driven by the sim clock. This is where the no-leakage rule is enforced.

## 3. Repository layout

```
src/saber/           Python package (installed in editable mode by uv)
  cli.py             `saber` command: backfill, advance, status, ...
  config.py          paths and settings from env / .env
  db.py              DuckDB connection helpers (M2)
  load.py            loads one completed_date from data/raw/ into raw.* (M2)
  ingest/            MLB Stats API client + raw cache (M1)
  transform.py       runs sql/ files in order (M2)
  agent/             tool loop, Tier 1 tools, Tier 2 SQL guard (M4)
  app/               Streamlit pages (M3)
sql/
  raw/               DDL for raw tables
  staging/           one file per staging model, numbered for run order
  analytics/         facts and dimensions the agent may query
  metrics/           Tier 1 metric queries (parameterized by as-of date)
context/             context library: schema docs, glossary, metrics, examples, agent instructions
tests/               pytest; fixtures are tiny hand-made JSON, never real bulk data
evals/               golden question set + runner (M5)
data/                gitignored: raw cache and saber.duckdb
docs/                this doc and later design notes
```

## 4. Data source (MLB Stats API)
Endpoints (schedule and boxscore shapes verified Dec 12, 2026; standings still to verify in M2):
- `GET /api/v1/schedule?sportId=1&date=YYYY-MM-DD&gameType=R`: games for a day, including `gamePk`, status, `officialDate`, doubleheader flags.
- `GET /api/v1/game/{gamePk}/boxscore`: team and player batting and pitching lines for one game.
- `GET /api/v1/standings?leagueId=103,104&season=2025&date=YYYY-MM-DD`: official standings, used **only** to build the reconciliation checks (final day and a few mid-season dates), never as a data source for our own standings.

Scope: regular season only (`gameType=R`). 2025 ran from the Tokyo Series (Mar 18) to Sep 28 (confirmed by the API: 2,430 games); the season window lives in config, not code.

Etiquette (MLBAM terms: individual, non-commercial, non-bulk): roughly 190 schedule calls plus about 2,430 boxscore calls, fetched once and cached. Throttle to about 1 request per second, send a descriptive User-Agent with no personal details, retry with backoff on 5xx, and never commit raw responses.

Cache layout: `data/raw/schedule/2025-04-01.json`, `data/raw/boxscore/778899.json`. The file path is the cache key, so rerunning a backfill costs zero requests.

## 5. Sim clock and the no-leakage rule
- `main.sim_state` holds one row: `sim_date DATE` (last day fully loaded) and `updated_at`.
- **Rule:** the database only contains games whose `completed_date <= sim_date`. `completed_date` is the day the game finished: the same as `officialDate`, except for suspended games, where it is the resume date. Every metric takes an `as_of` date and must satisfy `as_of <= sim_date`; the code rejects later dates.
- `saber advance --to D` (or `--days N`) loads every day in `(sim_date, D]` in order, then moves the clock. `saber advance` with no arguments means one day. It never fetches: if a cached file is missing, it stops with the clock on the last fully loaded day and says to run `saber backfill`.
- `saber reset` drops loaded data and sets the clock to the day before opening day.
- Nothing calls `date.today()` outside the CLI's live mode (post-MVP). Lint rule: grep for `today(` in CI later.

**Edge cases to handle explicitly**
| Case | Handling |
|---|---|
| Doubleheaders | Distinct `gamePk`; key on `gamePk`, never on (date, teams). |
| Postponed games | Stay listed on the original date with `codedGameState` `D`, but `abstractGameState` is still `Final`, so **filter on `codedGameState = 'F'`**. They reappear on the makeup date with the same `gamePk`. |
| Suspended / resumed games | Listed on both the start date and the resume date with the same `gamePk`; `officialDate` is the **start** date on both. **Load on the resume date** (`completed_date`), so a result never appears before it happened: skip the listing that has `resumeGameDate` and load the other one. Keep `official_date` as a column. Fetch and `saber verify` count each game once by `officialDate`, which is fine because the cache is not the database. 2025 has four: 777861, 777623, 777294, 776907. |
| `seasonStats` in boxscores | Season-to-date totals whose as-of date is unverified. Never load them; use only per-game `stats`. |
| Trades | Player stats roll up by player across teams; team splits keep `team_id` per game. |
| Late stat corrections | Out of scope for replay; the `--lookback N` reload flag exists for future live use. |

## 6. Ingestion is idempotent
"Idempotent" means running the same load twice leaves the same result as running it once. Loading a date deletes that date's rows in each raw table and reinserts them, inside one transaction. Re-advancing over an already-loaded range is therefore safe and becomes the basis for the lookback reload.

Raw tables keep the JSON close to the source (`raw.schedule_games`, `raw.boxscore_team`, `raw.boxscore_batting`, `raw.boxscore_pitching`), each with `completed_date` (the load date), `official_date`, `game_pk`, and `_loaded_at`.

## 7. Modeling layers
| Layer | Purpose | Examples |
|---|---|---|
| `raw` | Faithful copy of source fields, typed but not cleaned. | `raw.boxscore_batting` |
| `staging` | Rename to snake_case, cast types, dedupe, one row per natural key. | `staging.games`, `staging.player_game_batting` |
| `analytics` | Business-ready facts and dimensions. The **only** schema Tier 2 agent SQL can read. | `analytics.fct_games`, `analytics.fct_batting_game`, `analytics.fct_pitching_game`, `analytics.dim_teams`, `analytics.dim_players` |
| metrics | Not a schema: parameterized SQL in `sql/metrics/` that takes `:as_of`. | standings, batting leaders, pitching leaders, player season line |

Transforms are plain `.sql` files run in filename order by `saber transform` (called automatically at the end of `advance`). Each file is `CREATE OR REPLACE TABLE ... AS SELECT ...`; rebuilding fully each time is fine at this data size (a season is about 2,430 games).

**Lahman** (stretch, after M3): loaded once into `lahman.*`, seasons through 2024 only, used for historical context, never joined into 2025 metrics in the MVP. The 2025 season is never loaded; the validation test reads it from a file (see §10).

## 8. Tier 1 metrics
Each metric is one SQL file plus a Python function with a docstring and a test. Definitions (with formulas and qualifying rules such as 3.1 PA per team game) live in `context/metrics.md`, which serves as the single source both humans and the agent read. MVP set: standings (W, L, pct, GB, division and league, last-10, streak), batting leaders (AVG, OBP, SLG, OPS, HR, RBI, SB), pitching leaders (ERA, WHIP, K, W, SV, IP), player season line.

**Build order:** load the full season first, then build and validate stats against it; day-by-day replay comes last in M2. M2 builds basic standings (W, L, pct) and the player and team season lines, because validation needs them. Batting: G, PA, AB, R, H, 2B, 3B, HR, RBI, SB, CS, BB, SO, AVG, OBP, SLG, OPS. Pitching: G, GS, W, L, SV, IP, H, R, ER, HR, BB, SO, ERA, WHIP. Rates are calculated from summed counts, never by averaging per-game rates. M3 adds the leaderboards and the remaining standings columns.

## 9. Agent (M4, outline)
- Own loop on the Anthropic Python SDK tool runner. Default model `claude-sonnet-5-5`, compared against `claude-haiku-5-5` on the golden set.
- **Tier 1 tools:** call tested metric functions; preferred whenever a question maps to one.
- **Tier 2 tool:** `run_sql(query)` uses a read-only DuckDB connection, allows a single `SELECT` statement against `analytics.*` only, auto-applies the clock (`as_of <= sim_date`), and enforces a row limit and timeout.
- Every answer shows the SQL, states assumptions, and asks when a term is not in the glossary.
- The system prompt is assembled from `context/` files, so improving answers means editing markdown, not code.

## 10. Testing and evals
- **Unit tests** on tiny hand-written JSON fixtures: parsing, idempotent reload, clock rejection of future dates, doubleheader and postponement handling.
- **Validation checks** (M2): a fixed list; M2 is done when they pass. They run only when a loaded database exists (marked `@pytest.mark.data`).
  1. Final-day standings W-L for all 30 teams match official 2025 standings. The expected values are a 30-row CSV of facts (team, W, L) in `tests/fixtures/`, which is not raw MLB data.
  2. Standings match the official ones on two or three mid-season dates, stored the same way.
  3. Full-season team totals match Lahman 2025.
  4. Full-season player totals match Lahman 2025, including players who changed teams. Match on name and team, and review the leftovers by hand.
  5. Last, once checks 1–4 pass: replay to June 1 in a separate temporary database. Results as of June 1 match those from the full-season database.

  Any difference that remains is listed in the test with its reason. The Lahman files are downloaded by hand to `data/lahman/` (gitignored) and never loaded into the database; checks 3 and 4 skip with a clear message if they are missing.
- **Golden set** (M5): 15–20 questions with expected answers and the as-of date, scored by a runner in `evals/`. Target: at least 80% correct.

## 11. Configuration and secrets
`.env` (gitignored) holds `ANTHROPIC_API_KEY`, plus optional overrides `SABER_DATA_DIR` and `SABER_DB_PATH`. `.env.example` documents every variable with no real values.

## 12. Open questions
1. ~~Suspended games~~ Decided Dec 12, 2026: load them on the day they finished, not their `officialDate` (see §5).
2. ~~Boxscore vs live feed~~ Decided in M1: boxscore is enough. In four sampled games, its W/L/SV matched the live feed and its player lines summed to the team totals.
3. ~~Retrosheet fallback~~ Decided Dec 12, 2026: not needed for 2025, because the full backfill completed without errors. Revisit if the project goes beyond 2025 and pulls daily data from the API; check first how soon Retrosheet publishes new games.
4. ~~Should `advance` also fetch?~~ Decided Dec 12, 2026: no. `advance` only reads the cache. If a file is missing it stops, leaves the clock on the last fully loaded day, and says to run `saber backfill` (see §5).
5. Live data (post-MVP): `backfill` never re-downloads a cached file, so a schedule fetched before the day's games finish would stay stale. Live mode must re-fetch recent days, which also picks up stat corrections, and then run `backfill` and `advance` in order as one daily step.
6. Lahman 2025 files: do the team and player files include every stat we check, and how many players fail to match on name and team? Settle with a small trial in M2 before writing checks 3 and 4.
