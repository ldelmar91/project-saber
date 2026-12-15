# Design Doc: Project Saber (MVP)

_Version 4, Dec 14, 2026. Companion to [PROJECT_BRIEF.md](../PROJECT_BRIEF.md): the brief says **what and why**, this doc says **how**. Keep it short; update it when a design choice changes._

## 1. Goals recap
Build a DuckDB warehouse of Retrosheet regular-season game data, starting with 2025 and then extending toward 1961–2026. Serve standings, leaders and player stats for any loaded season or date range, and let a chat agent explore the data with visible SQL. See the brief for non-goals.

## 2. System overview

```
Retrosheet season zips ──► fetch (Python, one file per season)
                             │
                             ▼
                        data/raw/retrosheet/  (gitignored cache)
                             │  load: one season at a time
                             ▼
   DuckDB  raw.*  ──►  staging.*  ──►  analytics.*  ──►  metrics (Tier 1 SQL)
                                            ▲                  │
                                            │                  ▼
                               Tier 2 agent SQL        Streamlit chat + dashboard
                               (read-only, guided by context/)

MLB Stats API 2025 cache ──► temporary database ──► validation of 2025 only
```

Two separate steps keep things testable:
- **Fetch** (network → `data/raw/`): idempotent, safe to rerun, skips files already cached.
- **Load** (`data/raw/` → DuckDB): reads only the cache and replaces one season at a time.

## 3. Repository layout

```
src/saber/           Python package (installed in editable mode by uv)
  cli.py             `saber` command: fetch, load, status, ...
  config.py          paths and settings from env / .env
  db.py              DuckDB connection helpers (M2)
  retrosheet/        fetch season zips and load them into raw.* (M2)
  load.py            loads cached MLB Stats API games, for validation only (M2)
  ingest/            MLB Stats API client + raw cache (M1)
  transform.py       runs sql/ files in order (M2)
  agent/             tool loop, Tier 1 tools, Tier 2 SQL guard (M4)
  app/               Streamlit pages (M3)
sql/
  raw/               DDL for Retrosheet raw tables
  raw_mlb/           DDL for the MLB Stats API tables used in validation
  staging/           one file per staging model, numbered for run order
  analytics/         facts and dimensions the agent may query
  metrics/           Tier 1 metric queries (parameterized by date or season range)
reference/           small hand-made CSVs: team_seasons.csv (names, leagues, divisions)
context/             context library: schema docs, glossary, metrics, examples, agent instructions
tests/               pytest; fixtures are tiny hand-made files, never real bulk data
evals/               golden question set + runner (M5)
data/                gitignored: raw cache and saber.duckdb
docs/                this doc and later design notes
```

## 4. Data sources

**Retrosheet (source of truth).** Season zips at `https://www.retrosheet.org/downloads/YYYY/YYYYcsvs.zip`, listed through 2026. The 2025 zip was opened and profiled on Dec 14, 2026: 10 MB, 2,430 regular-season games, no duplicate keys, and no blanks in the stats checked.

| File | Grain | Use |
|---|---|---|
| `gameinfo.csv` | one row per game | date, teams, score, game type, which records exist (`box`, `pbp`) |
| `teamstats.csv` | one row per team per game per `stattype` | team lines, league totals, checks |
| `batting.csv` | one row per player per game per `stattype` | batting stats |
| `pitching.csv` | one row per pitcher per game per `stattype` | pitching stats, W, L, SV |
| `allplayers.csv` | one row per player per team per season | names, bats and throws only; its game counts include the postseason |
| `biodata.zip` (separate download) | people, places and teams | birth and debut dates (`biofile0.csv`), team cities and nicknames (`teams0.csv`); no leagues or divisions |

`fielding.csv` and `plays.csv` are not loaded in the MVP.

**Team reference (hand-made).** `reference/team_seasons.csv` has one row per team code and span of seasons: `team_id`, `first_season`, `last_season`, `team_name`, `league`, `division`. It is needed because Retrosheet's files have no leagues or divisions, and some nicknames are out of date (Tampa Bay is still "Devil Rays"). Check 2025 against the MLB Stats API cache and spot-check older seasons by hand.

Scope: regular season, including tiebreaker games (`gametype` `playoff`), which MLB counts as regular-season games.

Etiquette: one file at a time with a pause between files, a generic User-Agent with no personal details, retry with backoff, and never download a cached file again. Retrosheet's attribution statement must appear in the README and the app.

Cache layout: `data/raw/retrosheet/2025csvs.zip`. The file path is the cache key.

**MLB Stats API (validation of 2025 only).** The M1 cache holds 195 schedules and 2,430 boxscores for 2025 in `data/raw/schedule/` and `data/raw/boxscore/`. Nothing new is fetched in the MVP. Known traps when reading it: filter on `codedGameState = 'F'`, because postponed games still report `abstractGameState` `Final`; suspended games are listed on two dates with one `gamePk`; never use `seasonStats`.

## 5. Data rules and edge cases
- **History range:** 2025 first. After the trial, record the download size, load time, row counts and database size, estimate the full range from them, and have the owner choose the first season. The target is 1961.
- **No hardcoded "today":** "this season" and "now" mean the latest loaded season. Nothing calls `date.today()` or `datetime.now()`.
- **No silent gaps:** staging keeps Retrosheet's completeness flags, and a coverage table shows games with and without a box score by season. The agent mentions gaps that affect an answer.

| Case | Handling |
|---|---|
| Several versions of a stat line | `stattype` can be `value`, `official`, `lower` or `upper`. Staging keeps only `value`, so nothing is counted twice. |
| Game types | Staging keeps `gametype` `regular` and `playoff` (tiebreaker games). Never use the `tiebreaker` column for this: it is filled in for every 2025 regular-season game. |
| Doubleheaders | Distinct `gid`; key on `gid`, never on (date, teams). |
| Suspended games | Counted on the date they started, which is how Retrosheet dates them. `suspend` holds the date they finished. |
| Missing values | A blank means unknown, not zero. Keep it null and never replace it with 0. Sum each column separately, because `sum(a + b)` drops the whole row when either is blank. Season tables count the games with a blank stat in `incomplete_games`. |
| Confusing pitching columns | `p_w` is walks, `p_wp` is wild pitches, and `wp`, `lp` and `save` mark the decision. Staging renames them. |
| Innings | Store outs (`p_ipouts`). ERA is `27 * er / outs`; show innings as 6.1 only for display. |
| Earned runs | Pitchers' earned runs can add up to more than the team's (23 team games in 2025) because of how errors are charged to relievers. This is not an error. |
| Reused team names | `LAA` is the 1961–64 Angels and `ANA` is today's. Show names from `dim_teams`, not codes. |
| Trades | Player stats roll up by player across teams; team splits keep the team per game. |
| Careers that began before the first loaded season | Player totals say "since <first season>", and players who debuted earlier are flagged. |
| Short seasons (1981, 1994, 1995, 2020) | Qualifying rules use each team's actual games played, never 162. |
| Relocated teams | Keep Retrosheet's team code per season. Grouping codes into franchises is an open question (§12). |

## 6. Ingestion is idempotent
"Idempotent" means running the same load twice leaves the same result as running it once. Loading a season deletes that season's rows in each raw table and reinserts them, inside one transaction. Corrected Retrosheet releases are handled the same way: fetch the season again with `--refresh`, then load it.

- `saber fetch --season 2025` (or `--from 1961 --to 2026`) downloads what is missing from the cache.
- `saber load --season 2025` (or a range) loads cached seasons, then runs the transforms. It never fetches: if a file is missing, it stops and says to run `saber fetch`.

Raw tables keep the CSV columns close to the source (`raw.gameinfo`, `raw.teamstats`, `raw.batting`, `raw.pitching`, `raw.allplayers`), each with `season` and `_loaded_at`. The loader adds `season` from the file name where the file lacks it. `raw.biofile`, `raw.teams` and `raw.team_seasons` are not split by season, so each load replaces them whole.

## 7. Modeling layers
| Layer | Purpose | Examples |
|---|---|---|
| `raw` | Faithful copy of source fields, typed but not cleaned. | `raw.batting` |
| `staging` | Rename to readable snake_case, keep regular-season `value` rows, one row per natural key. | `staging.games`, `staging.player_game_batting` |
| `analytics` | Business-ready facts and dimensions. The **only** schema Tier 2 agent SQL can read. | See the table below. |
| metrics | Not a schema: parameterized SQL in `sql/metrics/` that takes `:start_date` and `:end_date`, or `:first_season` and `:last_season` when it reads the season tables. | standings, batting leaders, pitching leaders, player season line |

| Analytics table | One row per | Built from |
|---|---|---|
| `fct_games` | game | `gameinfo` |
| `fct_team_game` | game, team | `teamstats` |
| `fct_batting_game` | game, team, player | `batting` |
| `fct_pitching_game` | game, team, player | `pitching` |
| `agg_batting_season` | season, team, player | `fct_batting_game` |
| `agg_pitching_season` | season, team, player | `fct_pitching_game` |
| `agg_team_season` | season, team | `fct_team_game` |
| `dim_players` | player | `biofile`, `allplayers` |
| `dim_teams` | season, team | `teams`, `team_seasons` |
| `season_coverage` | season | `gameinfo`, plus blank counts from the fact tables |

Season tables store counts only. Rates such as AVG and ERA are calculated when queried. Careers add up the season tables; date ranges use the game tables.

**Reference SQL.** Learn from these projects, but write our own code: [mlb-forecasting-research](https://github.com/klassic12672/mlb-forecasting-research) (same CSVs in DuckDB), [baseball.computer](https://github.com/droher/baseball.computer) (standings, data checks), [retrosheet-dbt](https://github.com/sturosenberg/retrosheet-dbt) (leaderboards, qualifying rules) and [baseball-genius](https://github.com/tfhammond/baseball-genius) (reconciliation checks).

Transforms are plain `.sql` files run in filename order by `saber transform` (called automatically at the end of `load`). Each file is `CREATE OR REPLACE TABLE ... AS SELECT ...`. Rebuilding fully each time is the starting point; the trial checks that it stays fast enough for the full history.

## 8. Tier 1 metrics
Each metric is one SQL file plus a Python function with a docstring and a test. Definitions (with formulas and qualifying rules such as 3.1 PA per team game) live in `context/metrics.md`, which serves as the single source both humans and the agent read. MVP set: standings (W, L, pct, GB, league and division, last-10, streak), batting leaders (AVG, OBP, SLG, OPS, HR, RBI, SB), pitching leaders (ERA, WHIP, K, W, SV, IP), player season and career lines. Season and career lines read the season tables; date-range questions read the game tables. League leaders count only stats earned in that league, so queries keep team and league until the last step.

**Build order:** load 2025, check the 1961 file and settle the staging rules, build the game and season tables, validate 2025, make the size decision, then load the rest of the history and run the checks for every season. M2 builds basic standings (W, L, pct) and the player and team season lines, because validation needs them. Batting: G, PA, AB, R, H, 2B, 3B, HR, RBI, SB, CS, BB, SO, AVG, OBP, SLG, OPS. Pitching: G, GS, W, L, SV, IP, H, R, ER, HR, BB, SO, ERA, WHIP. Rates are calculated from summed counts, never by averaging per-game rates. M3 adds the leaderboards and the remaining standings columns.

## 9. Agent (M4, outline)
- Own loop on the Anthropic Python SDK tool runner. Default model `claude-sonnet-5-5`, compared against `claude-haiku-5-5` on the golden set.
- **Tier 1 tools:** call tested metric functions; preferred whenever a question maps to one.
- **Tier 2 tool:** `run_sql(query)` uses a read-only DuckDB connection, allows a single `SELECT` statement against `analytics.*` only, and enforces a row limit and timeout.
- Every answer shows the SQL, states assumptions, mentions data gaps and career cut-offs that affect the result, and asks when a term is not in the glossary.
- The system prompt is assembled from `context/` files, so improving answers means editing markdown, not code.

## 10. Testing and evals
- **Unit tests** on tiny hand-written CSV fixtures: parsing, idempotent reload, `stattype` and `gametype` filters, blanks kept as null, doubleheaders.
- **Validation checks** (M2): a fixed list; M2 is done when they pass. They run only when a loaded database exists (marked `@pytest.mark.data`).
  1. 2025 final standings W-L for all 30 teams match the official ones. The expected values are a 30-row CSV of facts (team, W, L) in `tests/fixtures/`.
  2. 2025 team totals match the cached MLB Stats API games, loaded into a temporary database.
  3. 2025 player totals match the same games. Match on name and team, with a short hand-made list for names spelled differently.
  4. For every loaded season: the game count is plausible, league wins equal league losses, player runs and hits add up to team totals, and games without a box score are counted.
  5. A fixed list of 10–15 team records and player seasons across the decades matches values looked up by hand on Baseball Reference and stored as a small CSV of facts. Never script these lookups.
  6. For every loaded season: each season table equals the sum of its game table, and every team in `fct_team_game` has exactly one row in `dim_teams`.

  Any difference that remains is listed in the test with its reason. Checks 2 and 3 skip with a clear message if the API cache is missing.
- **Golden set** (M5): 15–20 questions with expected answers, scored by a runner in `evals/`. Include one about a career that began before the first loaded season. Target: at least 80% correct.

## 11. Configuration and secrets
`.env` (gitignored) holds `ANTHROPIC_API_KEY`, plus optional overrides `SABER_DATA_DIR` and `SABER_DB_PATH`. `.env.example` documents every variable with no real values.

## 12. Open questions
1. ~~Suspended games~~ Decided Dec 12, 2026: load them on the day they finished. Changed Dec 14, 2026: with no replay, count them on the date they started, as Retrosheet does (see §5).
2. ~~Boxscore vs live feed~~ Decided in M1: boxscore is enough. In four sampled games, its W/L/SV matched the live feed and its player lines summed to the team totals.
3. ~~Retrosheet fallback~~ Decided Dec 12, 2026: not needed for 2025. Changed Dec 14, 2026: Retrosheet is now the source of truth, because the project covers many seasons.
4. ~~Should `advance` also fetch?~~ Decided Dec 12, 2026: no. `advance` was dropped on Dec 14, 2026; `load` follows the same rule (see §6).
5. Live 2027 data (post-MVP): the MLB Stats API uses different player and game IDs. The Chadwick Register maps player IDs; games need a matching rule. `backfill` never re-downloads a cached file, so live mode must re-fetch recent days.
6. ~~Lahman 2025 files~~ Closed Dec 14, 2026: Lahman is not used.
7. How far back should the history go? Decide after the 2025 trial, from measured size and load time. The target is 1961.
8. Is Retrosheet's 2026 file complete? Expect about 2,429 regular-season games, the number the MLB Stats API lists as final.
9. ~~Team names, leagues and divisions~~ Decided Dec 14, 2026: a hand-made `reference/team_seasons.csv`, because Retrosheet's files have no leagues or divisions (see §4).
10. Should franchise history be grouped when a team moves (for example, Montreal to Washington)? Decide before building career and franchise leaderboards in M3.
11. How messy are older seasons? Check 1961 for blanks, missing box scores, extra `stattype` rows, and whether games without a box score have player rows.
