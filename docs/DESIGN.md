# Design Doc: Project Saber (MVP)

_Version 12, Dec 30, 2026. Companion to [PROJECT_BRIEF.md](../PROJECT_BRIEF.md): the brief says **what and why**, this doc says **how**. Keep it short; update it when a design choice changes._

## 1. Goals recap
Build a DuckDB warehouse of the 2025 regular season from Lahman, Retrosheet, Baseball Savant and FanGraphs (done), then extend it to 2015–2026. Serve standings, leaders and player stats for the season or a date range, and let a chat agent explore the data with visible SQL. See the brief for non-goals.

## 2. System overview

```
Retrosheet, Chadwick, Savant, FanGraphs ─ fetch┐
Lahman, any blocked file ──► by hand ──────────┤
                                               ▼
                                  data/raw/<source>/  (gitignored cache)
                                               │  load: one source and season at a time
                                               ▼
   DuckDB  raw.*  ──►  staging.*  ──►  analytics.*  ──►  metrics (Tier 1 SQL)
                                            ▲                  │
                                            │                  ▼
                               Tier 2 agent SQL        Streamlit chat + dashboard
                               (read-only, guided by context/)
```

Two separate steps keep things testable:
- **Get the files** (→ `data/raw/`): a script for Retrosheet, the Chadwick Register, Savant and FanGraphs; by hand for Lahman and for any file a site won't give a script. Scripts skip files already cached.
- **Load** (`data/raw/` → DuckDB): reads only the cache and replaces one source and season at a time.

## 3. Repository layout

```
src/saber/           Python package (installed in editable mode by uv)
  cli.py             `saber` command: fetch, load, status, ...
  config.py          paths and settings from env / .env
  db.py              DuckDB connection helpers (M2)
  sources/           one module per source: lahman, retrosheet, fangraphs, savant (M2), ...
  raw_load.py        loads one CSV file into its raw table; shared by the sources
  load.py            loads one day of cached MLB Stats API games, for a season in progress (M8)
  ingest/            MLB Stats API client + raw cache (M1); game IDs, M7's rehearsal and, from M8, a season in progress
  transform.py       runs sql/ files in order (M2)
  agent/             tool loop, Tier 1 tools, Tier 2 SQL guard (M4)
  app/               Streamlit pages (M3)
  evals/             golden-set eval: fact checks, the judge and the run (M5)
sql/
  raw/               DDL for raw tables, one file per source table
  staging/           one file per staging model, numbered for run order
  analytics/         facts and dimensions the agent may query
  metrics/           Tier 1 metric queries (parameterized by date or season range)
reference/           small hand-made CSVs, such as ID matches that need a person; never stats
context/             context library: schema docs, glossary, metrics, examples, agent instructions
tests/               pytest; fixtures are tiny hand-made files, never real bulk data
evals/               golden questions, reference SQL and summary scores (M5); `saber eval` runs them
studies/             one folder per study: plan, SQL, scripts, attempt log and report; never data (S1)
data/                gitignored: raw cache and saber.duckdb
docs/                this doc, the download checklist (M2) and later design notes;
                     ideas/ from /brainstorm and plans/ from /replan
```

## 4. Data sources

Each stat has one named source in each answer. Where sources overlap, the others are checks.

**Source priority (approved Dec 27, 2026).** Lahman comes out once a year, months after the season, so it can be missing a season that Retrosheet already covers. Standings always come from Retrosheet, for full seasons too, because last 10, streak and "as of" dates need its games anyway (check 1 shows the records agree). Player and team season totals prefer Lahman and fall back to sums of the Retrosheet game tables for a season Lahman does not fully cover. One flag decides it for each season: `analytics.season_sources` sets `lahman_complete` when Lahman has every team in Retrosheet's season with at least as many games, and three totals tables (`fct_batting_season_totals`, `fct_pitching_season_totals`, `fct_team_season_totals`) hold each season's rows from the source it names. Season metrics and the agent read those tables, so nothing else chooses a source. The choice is made per season, never per player or per stat, so one answer never mixes sources, and the answer names the source it used. Fielding and the team and player dimensions have no fallback yet; loading a season without Lahman needs them built from Retrosheet and the Chadwick Register first. Neither source is live during a season.

**Calculated advanced stats (approved Dec 28, 2026).** Saber calculates wOBA, wRC+, FIP, ISO, BABIP, BB%, K%, BB/K and WPA from Retrosheet, for full seasons too, so a date range covering the season gives the season's number. The formulas are FanGraphs' published ones. wOBA, wRC+ and FIP also need its yearly constants, and wRC+ its five-year park factors; the season's constants apply to every date range in it. wRC+ is worked out for each team a player batted for, with that team's park and league, then averaged by plate appearances; on 2025 that came within 0.2 of FanGraphs for every batter with 100 PA, against 1.1 when his whole wOBA was used with each park. FanGraphs' published values for these stats stay in staging, where only tests read them. All but WPA are counted from the game tables, whose totals equal the plays' for every line of 2025, so they also work for a season that has only box scores (M8).

**WPA** (win probability added) is how much a player's plays changed his team's chance of winning. A win-expectancy table gives that chance for each inning, score, outs and bases, assuming two average teams; we build it from how many runs Retrosheet's plays show scoring from each outs-and-bases situation. A play's change goes to the batter, or to the runner on steals and other plays that aren't plate appearances, and the opposite goes to the pitcher. The table is adjusted for the home park with FanGraphs' park factors, because a run matters less where scoring is high; on 2025 that cut the worst miss against FanGraphs from 1.01 wins to 0.59 for batters and from 0.87 to 0.57 for pitchers. It has no home advantage, which made the match slightly worse. FanGraphs uses licensed tables, so our values come close but don't match exactly.

**WAR (approved Dec 28, 2026).** Saber calculates WAR by FanGraphs' method and stores it by game, so any dates add up. `docs/WAR_STUDY.md` has the research.
- **Pitchers** start from FIP with infield flies counted like strikeouts, minus the help from catcher framing, adjusted for the park's FIP factor and for a reliever's leverage. Infield flies and framing come from Savant's pitches, the rest from Retrosheet. A date range keeps the season's leverage and runs per win.
- **Batters** are the sum of batting, steals, extra bases taken, position, fielding, catcher framing, a league adjustment and replacement level.
  - **Fielding** is Savant's range and arm runs, or throwing and blocking for catchers, less the season's average at the position. `saber fetch` downloads it by day and position, so any dates add up. Its rows are matched to games by Retrosheet's innings, which also splits a doubleheader.
  - **Extra bases** are our own, by game, plus an equal amount per game that brings each player's season to Savant's total. Savant offers that only by season, so seasons match it and date ranges are close estimates.
  - **Framing** is our own model, the same one pitcher WAR uses.
- **Total WAR** will be the two added together.
- **A player's total** (`war`) is his batting WAR plus his pitching WAR.
- **FanGraphs' WAR** only checks ours and is never shown. It stays in `staging`, which the agent can't read.
- **Settings chosen to match FanGraphs on 2025**, to recheck when older seasons load: popups within 130 feet count as infield flies, framing is pulled toward average by 1,500 pitches, and extra bases taken are scaled by 0.73.

| Source | Owns | Grain | How we get it |
|---|---|---|---|
| Lahman | season batting, pitching and fielding (Retrosheet is the fallback, see below), team season totals, names, leagues, divisions | player, season, stint | one yearly download by hand |
| Retrosheet | game results, standings, player game lines, plays, anything by date range, and the counts and plays behind the calculated advanced stats | game; game and player; play | `saber fetch` |
| Baseball Savant | pitch and batted-ball tracking, expected stats (xwOBA) | pitch | `saber fetch` |
| FanGraphs | WAR; yearly constants and park factors; its other published advanced stats only check ours | player and season; season; season and team | `saber fetch`, or the member CSV export by hand if blocked |
| Chadwick Register | matching player IDs, never stats | person | `saber fetch` |

**Lahman.** Version 2025 was released Jan 2, 2026, covers 1871–2025 and comes as CSV. Load only the seasons in scope. A "stint" is one stretch with one team, so a traded player has several rows. Checked Dec 14, 2026: the download is a shared Box folder of 27 CSVs and a readme, about 42 MB. For 2025 it has 1,692 batting, 1,015 pitching, 2,244 fielding and 30 team rows. `Teams.csv` has leagues, divisions, franchise codes and Retrosheet team codes (`teamIDretro`), and all 1,470 players in the 2025 stats have a Retrosheet ID (`retroID` in `People.csv`). `retroID` is not unique across all seasons: 21 values repeat, none for a 2025 player. `Teams`, `People`, `Parks` and `Schools` start with a byte order mark, an invisible marker that must be stripped so it doesn't become part of the first column's name. License: CC BY-SA 3.0, with credit to SABR. The 2026 season arrives with the next yearly release.

**Retrosheet.** Season zips at `https://www.retrosheet.org/downloads/YYYY/YYYYcsvs.zip`, listed through 2026. The 2025 zip was opened and profiled on Dec 14, 2026: 10 MB, 2,430 regular-season games, no duplicate keys, and no blanks in the stats checked.

| File | Grain | Use |
|---|---|---|
| `gameinfo.csv` | one row per game | date, teams, score, game type, which records exist (`box`, `pbp`) |
| `teamstats.csv` | one row per team per game per `stattype` | team lines, league totals, checks |
| `batting.csv` | one row per player per game per `stattype` | batting stats |
| `pitching.csv` | one row per pitcher per game per `stattype` | pitching stats, W, L, SV |
| `plays.csv` | one row per play | play-by-play: situation, result, runners; 193,767 rows in 2025 |

`allplayers.csv`, `fielding.csv` and `biodata.zip` are not loaded, because Lahman covers names, fielding and biographical facts.

Scope: regular season, including tiebreaker games (`gametype` `playoff`), which MLB counts as regular-season games.

Etiquette for scripted downloads: one file at a time with a pause between files, a generic User-Agent with no personal details, retry with backoff, and never download a cached file again. Follow each site's `robots.txt`. If a site blocks the script (a 403, a CAPTCHA or a lasting rate limit), stop and say which file to get by hand; never disguise the script as a browser or work around the block. Retrosheet's attribution statement must appear in the README and the app.

**Baseball Savant.** One row per pitch, with MLB player IDs and `game_pk`. Fetched by script in short date ranges, regular season only, one request at a time. MLB's terms prohibit automated scripts; the owner chose to script private pulls anyway (see the brief's Key decisions). Results are cut off at 25,000 rows without warning, so `saber fetch` asks for five days at a time, keeps all 119 columns, and stops if a file reaches the limit, repeats a pitch or holds anything but regular-season pitches from its dates. Checked Dec 15, 2026 for 2025: 39 files, about 15 minutes and 466 MB; 712,528 pitches with no repeats, the largest file 22,604. All 2,430 games match the crosswalk, every batter and pitcher is in `dim_players`, and home runs and plate appearances match Retrosheet in every game. `robots.txt` allows everything and sets no crawl delay. Its documented columns have no RBI, earned runs, stolen bases or pitching decisions.

**FanGraphs.** Season leaderboards for batting and pitching, with no minimum playing time, so about two files per season. Include the FanGraphs player ID. `saber fetch` reads the data embedded in the leaderboard page, 100 players at a time, because `robots.txt` forbids asking for every row at once. It caches every column under FanGraphs' own names, in `batting.csv` and `pitching.csv`, and stops if a page has no data or the player count is wrong. Checked Dec 14, 2026 for 2025: 24 requests, about 30 seconds and 8 MB; 1,470 batters with 475 columns and 873 pitchers with 544. Every player has one row, matches the Chadwick Register, and agrees with Lahman on the counts compared. This access is unsupported and could be blocked; the fallback is the member export, whose column names may differ. `saber fetch` will also read the constants and park factors pages, about two requests per season. FanGraphs' terms (section 17) say to access the service only through the interface it provides; the owner accepts that risk for private use.

**Chadwick Register.** Free CSVs that map Retrosheet, MLB, FanGraphs and Baseball Reference player IDs. Attribution required.

**Cache layout:** `data/raw/<source>/`, with a season folder where files are split by season, such as `data/raw/savant/2025/2025-04-02_2025-04-06.csv`. [DOWNLOADS.md](DOWNLOADS.md) lists each download: the page, filters, file name and expected rows.

**MLB Stats API.** Supplies a season Retrosheet hasn't published (below). For other seasons, the cached schedule only matches Savant's `game_pk` to Retrosheet's `gid`. There it supplies IDs, and scores only to check each match, never a stat. Adding 2015–2024 needs those seasons' schedules (not box scores), which the owner's decision of Dec 30, 2026 allows (see the brief's terms section). The fallback is matching Savant's own date, home team and final score.

**A season in progress.** [INGEST_DESIGN.md](INGEST_DESIGN.md) has the approved design (Dec 31, 2026) and the results of replaying 2025 and 2026 day by day. M8 builds it and proves it on 2026, in a separate database (`saber in-season`). M12 runs it live. The MLB tables exist in every database, and are empty where they aren't used. The game tables, `dim_players` and `dim_teams` take MLB's rows only for a season Retrosheet (for teams, Lahman) doesn't have, so loading Retrosheet replaces them all at once.

**Savant downloads (M8).** Keep the CSV export: no official Savant API was found (Dec 28, 2026). Before adding seasons, take dates from each season's schedule, split a request that nears the row limit, and check each game's plate appearances against Retrosheet. Downloading recent days again is built in M8, step (a).

## 5. Data rules and edge cases
- **History range:** 2025 until M8. Step (b) adds 2026, and step (c) adds 2024 back to 2015. Lahman's earlier seasons give career season totals only. Answers that mix the two say which stats start in 2015.
- **Tracking changes:** Statcast's equipment changed in 2020. Check whether measures such as spin rate compare across that year before the agent compares them.
- **No hardcoded "today":** "this season" and "now" mean the latest loaded season. The clock never chooses data: nothing uses `date.today()` or `datetime.now()` to pick a season, date or filter. The one clock read, `saber.app.history.now()`, only timestamps saved Ask chats.
- **No silent gaps:** unmatched players and games, and games without a box score, are counted in a coverage table. The agent mentions gaps that affect an answer.

| Case | Handling |
|---|---|
| Several versions of a stat line | `stattype` can be `value`, `official`, `lower` or `upper`. Staging keeps only `value`, so nothing is counted twice. |
| Game types | Staging keeps `gametype` `regular` and `playoff` (tiebreaker games). Never use the `tiebreaker` column for this: it is filled in for every 2025 regular-season game. |
| Doubleheaders | Distinct `gid`; key on `gid`, never on (date, teams). |
| Suspended games | Counted on the date they started, which is how Retrosheet dates them. `suspend` holds the date they finished. The play file dates each play by the day it happened, so `staging.retrosheet_plays` takes the game's date instead. |
| Missing values | A blank means unknown, not zero. Keep it null and never replace it with 0. Sum each column separately, because `sum(a + b)` drops the whole row when either is blank. |
| Blank flags | The one exception: Retrosheet's yes-or-blank flags (`wp`, `lp`, `save`, `p_gs`, `p_gf`, `p_cg`, `dh`, `ph`, `pr`) use a blank for "no", so staging turns it into 0. Totals made this way match Lahman. |
| "No play" rows | Retrosheet marks events such as substitutions with `NP` rows (628 in the 2025 regular season). They change nothing, so staging drops them and `play_number` has gaps. |
| Plays that aren't plate appearances | Steals, wild pitches and similar have `plate_appearances` = 0. Count with `sum(plate_appearances)`, never `count(*)`. |
| Switch hitters | The plays file gives their side as B. Staging assumes the side opposite the pitcher's hand. Savant will have the actual side. |
| Extra innings | They start with a runner on second (since 2020), so leave them out of run expectancy, along with the ninth, which a winning run can cut short. |
| Reached on error | Retrosheet's game files (`b_roe`) count every time a batter reached without a hit, walk, hit by pitch or interference and no out was made: 1,503 in 2025, against 1,008 on errors only. `reached_with_no_out_made` in `fct_batting_game` and `fct_team_game` has the broad count and `fct_plays.batter_reached_on_error` the strict one. |
| Confusing pitching columns | `p_w` is walks, `p_wp` is wild pitches, and `wp`, `lp` and `save` mark the decision. Staging renames them. |
| Innings | Store outs (`p_ipouts`). ERA is `27 * er / outs`; show innings as 6.1 only for display. |
| Earned runs | Pitchers' earned runs can add up to more than the team's (23 team games in 2025) because of how errors are charged to relievers. This is not an error. Lahman's team earned runs are the pitchers' sum, so they are higher than Retrosheet's team figure for 14 teams in 2025. |
| Different team codes | Sources use different codes. Join through `dim_teams` and show names, not codes. |
| Different player IDs | `dim_players` uses the Retrosheet ID as its key and holds the Lahman, MLB and FanGraphs IDs. Never join on names. |
| Savant games | Join through `staging.game_crosswalk`. It matches the MLB schedule to Retrosheet on date, home team and game number, then checks the away team and final score. All 2,430 games in 2025 match. Both sources date a suspended game by the day it started. `staging.game_matches` lists anything left over, and `saber load` warns about it. |
| Cut-off Savant files | A file at the row limit is incomplete. The load stops and says which date range to split. |
| Foul balls in Savant | Fouls have a `launch_speed` too: 111,259 in 2025, averaging 76.7 mph against 88.8 for balls in play. Exit velocity and hard-hit rate count only balls in play. |
| Savant metric formulas | Compared with Savant's leaderboards for every 2025 batter and pitcher on Dec 15, 2026. **xwOBA** leaves out catcher's interference and matches for all of them. **Average exit velocity** leaves out bunts and matches to rounding. **Hard-hit rate** divides by all balls in play, tracked or not, and matches for all but 29 of 1,537; those are at most 1.4 points off for players with 100 or more balls in play, apparently because Savant drops some untracked balls. **Whiff rate** counts foul tips as misses and bunts as swings; checked Dec 28, 2026, it matches for all 52 qualified pitchers and all but 8 of 145 qualified batters, who are within 0.2 points. |
| Bunts in Savant | Savant has no bunt column, and its text misses 38 of 2025's 1,268 bunts in play. Use Retrosheet's flag, linked by plate appearance. |
| Linking pitches to plays | `staging.plate_appearance_crosswalk` pairs the first plate appearance of a game in one source with the first in the other, and so on. It works for all 182,926 in 2025. A game where the counts differ is left out. |
| Players replaced during a plate appearance | Savant credits whoever finished it. Scoring rules charge a strikeout to the batter who left with two strikes, and a walk to the pitcher who left behind in the count. This explains every difference in 2025: 3 batters and 15 pitchers. |
| Savant plate appearances | Count rows with an `events` value, leaving out `truncated_pa` (a plate appearance cut short, such as by a runner making the last out). That gives Retrosheet's count in every 2025 game. |
| Overlapping Savant files | Keep one row per `game_pk`, `at_bat_number` and `pitch_number`. |
| Trades | Player stats roll up by player across stints; team splits keep the team. FanGraphs may show one combined row, so compare at player level. |
| Plate appearances | Lahman's batting file has no PA column, so use AB + BB + HBP + SH + SF. This misses times reached on interference, 88 in all of 2025. |
| Career questions | Not answered while only 2025 is loaded. The agent says so. |
| Short seasons (2020, when added) | Qualifying rules use each team's actual games played, never 162. |

## 6. Ingestion is idempotent
"Idempotent" means running the same load twice leaves the same result as running it once. Loading a source and season deletes those rows in each raw table and reinserts them, inside one transaction. Corrected releases are handled the same way: replace the cached file (`--refresh` for scripted sources), then load again.

- `saber fetch --season 2025 [--source fangraphs]` downloads missing Retrosheet, Chadwick and FanGraphs files.
- `saber load --season 2025 [--source savant]` loads cached files, then runs the transforms. It never fetches: if a file is missing, it stops and names the command or checklist step.

Raw tables keep the CSV columns close to the source and are named by source, such as `raw.retrosheet_batting`, `raw.lahman_batting`, `raw.savant_pitches` and `raw.fangraphs_batting`. Each has `season` and `_loaded_at`. Tables that are not split by season, such as Lahman's people file and the Chadwick Register, have no `season` and are replaced whole.

## 7. Modeling layers
| Layer | Purpose | Examples |
|---|---|---|
| `raw` | Faithful copy of source fields, typed but not cleaned. | `raw.retrosheet_batting` |
| `staging` | Rename to readable snake_case, apply each source's filters, one row per natural key. | `staging.retrosheet_games`, `staging.savant_pitches` |
| `analytics` | Business-ready facts and dimensions. The **only** schema Tier 2 agent SQL can read. | See the table below. |
| metrics | Not a schema: parameterized SQL in `sql/metrics/` that takes `$start_date` and `$end_date`, or `$first_season` and `$last_season` when it reads the season tables. | standings, batting leaders, pitching leaders, player season line |

| Analytics table | One row per | Built from |
|---|---|---|
| `fct_games` | game | Retrosheet `gameinfo` |
| `fct_team_game` | game, team | Retrosheet `teamstats` |
| `fct_batting_game` | game, team, player | Retrosheet `batting` |
| `fct_pitching_game` | game, team, player | Retrosheet `pitching` |
| `fct_plays` | play | Retrosheet `plays` |
| `fct_pitches` | pitch | Savant |
| `fct_batting_season` | season, player, stint | Lahman |
| `fct_pitching_season` | season, player, stint | Lahman |
| `fct_fielding_season` | season, player, stint, position | Lahman |
| `fct_team_season` | season, team | Lahman |
| `season_constants` | season | FanGraphs |
| `park_factors` | season, team | FanGraphs |
| `league_baselines` | season, league | `fct_batting_game`, with `season_constants` |
| `win_expectancy` | season, home team, inning, half, score difference, outs, bases | Retrosheet `plays`, with `park_factors` |
| `fct_play_wpa` | play | Retrosheet `plays`, with `win_expectancy` |
| `leverage_index` | season, inning, half, score difference, outs, bases | Retrosheet `plays`, with `win_expectancy` |
| `fct_framing_game` | game, catcher, pitcher | Savant, with the catcher from Retrosheet |
| `fct_pitcher_war_game` | game, team, player | Retrosheet and Savant, with `park_factors` |
| `fct_runner_advances` | play, runner | Retrosheet `plays`, with hit distance from Savant |
| `fct_fielding_runs_game` | game, team, player, position | Savant, with innings from Retrosheet |
| `fct_batter_war_game` | game, team, player | Retrosheet and Savant, with `season_constants` and `park_factors` |
| `dim_players` | player | Lahman, Chadwick Register |
| `dim_teams` | season, team | Lahman |
| `source_coverage` | season, source | row counts, unmatched players and games |
| `season_sources` | season | Lahman and Retrosheet team counts: which source answers the season's totals |
| `fct_batting_season_totals` | season, player, team | Lahman or Retrosheet, as `season_sources` says |
| `fct_pitching_season_totals` | season, player, team | Lahman or Retrosheet, as `season_sources` says |
| `fct_team_season_totals` | season, team | Lahman or Retrosheet, as `season_sources` says |

The Lahman season tables store counts only; rates such as AVG and ERA are calculated when queried. The FanGraphs tables store only WAR, constants and park factors, not counts or the stats we calculate, so the agent can't pick the wrong source.

**Table designs (approved Dec 14, 2026).** For M2 step 1. All of them are built. The FanGraphs and plays tables were added for step 2.

Staging has one table per raw table, plus seven for a season in progress (`mlb_player_links`, `mlb_season_teams`, `mlb_games`, `mlb_batting`, `mlb_pitching`, `mlb_team_games` and `unmatched_ids`), and three that match sources: `game_matches` (every attempt, with a status), `game_crosswalk` (`game_id` and `game_pk` for matched games only, 2,430 rows) and `plate_appearance_crosswalk` (182,926 rows). It renames columns (`p_w` becomes `walks_allowed`) and filters rows: Retrosheet stat tables keep `stattype = 'value'`, all Retrosheet tables keep regular-season and tiebreaker games, and the Chadwick table keeps people with a Retrosheet ID. Columns we don't use, such as starting lineups, stay in raw. Joins between sources happen in analytics, except for matching game IDs.

| Analytics table | Key | 2025 rows |
|---|---|---|
| `dim_players` | `player_id` (Retrosheet ID) | 1,470 |
| `dim_teams` | `season, team_id` | 30 |
| `fct_batting_season` | `season, player_id, stint` | 1,692 |
| `fct_pitching_season` | `season, player_id, stint` | 1,015 |
| `fct_fielding_season` | `season, player_id, stint, position` | 2,244 |
| `fct_team_season` | `season, team_id` | 30 |
| `fct_games` | `game_id` (Retrosheet `gid`) | 2,430 |
| `fct_team_game` | `game_id, team_id` | 4,860 |
| `fct_batting_game` | `game_id, team_id, player_id` | 71,550 |
| `fct_pitching_game` | `game_id, team_id, player_id` | 20,868 |
| `season_constants` | `season` | 1 |
| `park_factors` | `season, team_id` | 30 |
| `league_baselines` | `season, league` | 2 |
| `win_expectancy` | `season, home_team_id, inning, is_bottom, home_score_difference, outs, bases` | 302,400 |
| `fct_play_wpa` | `game_id, play_number` | 189,311 |
| `leverage_index` | `season, inning, is_bottom, home_score_difference, outs, bases` | 9,600 |
| `fct_framing_game` | `game_id, catcher_id, pitcher_id` | 21,287 |
| `fct_pitcher_war_game` | `game_id, team_id, player_id` | 20,868 |
| `fct_runner_advances` | `game_id, play_number, runner_id` | 31,562 |
| `fct_fielding_runs_game` | `game_id, team_id, player_id, position` | 45,645 |
| `fct_batter_war_game` | `game_id, team_id, player_id` | 71,550 |
| `fct_plays` | `game_id, play_number` | 189,311 |
| `fct_pitches` | `game_id, at_bat_number, pitch_number` | 712,528 |
| `source_coverage` | `season, source` | 4 |
| `season_sources` | `season` | 1 |
| `fct_batting_season_totals` | `season, player_id, team_id` | 1,692 |
| `fct_pitching_season_totals` | `season, player_id, team_id` | 1,015 |
| `fct_team_season_totals` | `season, team_id` | 30 |

Main columns:
- `dim_players`: Lahman, MLB, FanGraphs and Baseball Reference IDs, name, bats, throws, birth date, debut.
- `dim_teams`: name, league, division, franchise, and each source's team code.
- `fct_games`: date, game number, home and away teams, scores, winner and loser, pitchers of record, day or night, attendance, and completion date for suspended games.
- `season_sources`: `lahman_complete`, `season_totals_source` (`lahman`, `retrosheet`, or `mlb` for a season neither has published), `games_source` (`retrosheet` or `mlb`: where the season's games and dates come from, which metrics name as their source), and each source's teams and team games, which show why the flag is set.
- Season totals tables: `league`, `team_order` (the order a player joined his teams), `source`, and only the counts check 2 shows both sources agree on. Lahman stints with the same team are added together, because Retrosheet can't tell them apart. Team earned runs are the pitchers' sum in both sources.
- `source_coverage`: player lines, players, players missing from `dim_players`, games, and games without a box score or play-by-play. Unmatched games are counted for Savant, the only source whose games need matching.
- `season_constants`: the league's wOBA and runs per plate appearance, the wOBA scale and weights, and the FIP constant. `published_season`, here and in `park_factors`, is the season FanGraphs published them for: last season only while a season is in progress and its own aren't loaded.
- `park_factors`: FanGraphs' five-year factor as a ratio, already halved because a team plays half its games at home. FanGraphs gives nicknames, matched to Lahman's team names within the season; a test checks that every team matches.
- `league_baselines` (approved Dec 28, 2026): weighted runs created per plate appearance for each league, calculated once so that every wRC+ query divides by the same number.
- `win_expectancy` (approved Dec 28, 2026): the home team's chance of winning, by home park. Inning 10 stands for any extra inning, and score differences stop at 10 either way.
- `fct_play_wpa` (approved Dec 28, 2026): the chance before and after each play, `win_probability_added` for the batting team, the batter or runner who gets the credit, and the pitcher. Unlike rates, WPA adds up, so it can be stored by play.
- `fct_plays`: inning, batter, pitcher and their sides, score, outs and bases before the play, count, pitch sequence, batted-ball type, runs, and the batter's result as 0-or-1 columns named as in the batting tables.
- `fct_pitches`: situation before the pitch, pitch type, speed, spin, movement and location, result, contact and expected stats, swing, and change in expected runs. The last pitch of a plate appearance has the `play_number` that ended it.
- Stat tables: counts only, with the same column names in the season and game versions.

Decisions:
1. **Team key:** Retrosheet's team code, to match how players are keyed. In 2025 only the Angels differ from Lahman (`ANA`, not `LAA`).
2. **Players included:** only those in a loaded season, which also avoids the 21 repeated `retroID` values.
3. **Rows with no plate appearance:** kept, because games played depends on them. They are 22,693 of the 71,550 batting lines, mostly pitchers.
4. **Pitching names:** `hits_allowed`, `home_runs_allowed` and so on, so they can't be confused with batting. Strikeouts by a pitcher are `pitcher_strikeouts`.
5. **Team earned runs:** `pitcher_earned_runs` by season (Lahman) and `team_earned_runs` by game (Retrosheet), because the sources measure different things (§5).
6. **Season plate appearances:** the §5 formula. It gives 182,838 for 2025 against Retrosheet's 182,926; the 88 missing are all times reached on interference (`b_xi`), checked for every player.
7. **Blank flags:** Retrosheet's yes-or-blank flags become 0 in staging (§5).
8. **FanGraphs columns:** raw loads only the IDs, name, WAR, wOBA, wRC+ and FIP, plus the counts needed for checks. The cached files keep everything else, so adding a column later needs no new download.
9. **Players who never batted:** FanGraphs gives them a wOBA of 0 (797 players in 2025). Staging makes it null, so they don't rank as the worst hitters.
10. **Plays:** raw keeps every column. Runners' steals, errors, fielders, earned runs and who is charged with each run stay in raw, because they describe someone other than the batter and would be easy to sum wrongly. Add them when a question needs them. WPA needed one: staging's `acting_runner_id`, the runner a play without a plate appearance is about.
11. **Pitches** (approved Dec 15, 2026): raw loads 46 of Savant's 119 columns. Left out are eight empty ones, scores and fielders that Retrosheet has, and detail such as flight path, ages, rest days and win probability. Contact stats in `fct_pitches` are null for fouls, so they can't enter an average by accident; staging keeps them.
12. **Season sources** (approved Dec 27, 2026): one flag per season, `analytics.season_sources.lahman_complete`, decides whether Lahman or Retrosheet answers that season's totals. It is decided once, never per stat or per table.
13. **Season totals tables** (approved Dec 27, 2026): `fct_batting_season_totals`, `fct_pitching_season_totals` and `fct_team_season_totals` apply the flag once, so season metrics and the agent never rebuild Retrosheet totals or choose a source. Lahman's own season tables stay, because the validation checks compare against them. A test rebuilds the totals from Retrosheet for 2025 and gets Lahman's numbers, apart from 88 interference PA.
14. **Calculated advanced stats** (approved Dec 28, 2026): calculated when queried, as Tier 1 metrics. Rates are never stored by day, because they can't be added up. Their inputs are in `analytics` so Tier 2 can calculate splits.

`create table as select` can't declare a primary key, so tests check that each key is unique and that every player and team has a dimension row.

**Reference code.** This repo is public, so copy or translate code only where the license allows it, and credit it in the SQL file. Read the rest for ideas.

| Source | Start from | What it offers | License |
|---|---|---|---|
| Lahman | [cdalzell/Lahman](https://github.com/cdalzell/Lahman) (R) | batting formulas, worked examples | GPL: read only |
| Retrosheet | [abdwr3edata](https://github.com/beanumber/abdwr3edata) (R) | base-out states, pitch counts | CC0: reuse freely |
| Retrosheet | [retrosheet-sql-queries](https://github.com/mattdennewitz/retrosheet-sql-queries) (SQL) | run expectancy, win expectancy, wOBA; written for a different play file layout | MIT: reuse with credit |
| Retrosheet | [baseball.computer](https://github.com/droher/baseball.computer) (DuckDB SQL) | park factors, standings, data checks | CC BY-NC-SA: read only |
| Savant | [abdwr3edata](https://github.com/beanumber/abdwr3edata) and its [textbook](https://beanumber.github.io/abdwr3e/) (R) | framing and home run analysis | CC0 for the package; none found for the book |
| Savant | [statcast-lab](https://github.com/jmaslek/statcast-lab) (Python) | pitch mix, batted-ball and framing calculations | none found: read only |
| FanGraphs | [FIP](https://library.fangraphs.com/pitching/fip/) and [wOBA](https://library.fangraphs.com/offense/woba/) guides, [yearly constants](https://www.fangraphs.com/guts.aspx?type=cn) | published formulas; no calculation code worth adopting found | formulas only |

Transforms are plain `.sql` files run in filename order by `saber transform` (called automatically at the end of `load`). Each file is `CREATE OR REPLACE TABLE ... AS SELECT ...`. Rebuilding fully each time is the starting point; the [size report](SIZE_REPORT.md) puts it at 1.5–3.5 minutes for 2015–2025, against a few seconds now.

## 8. Tier 1 metrics
Each metric is one SQL file plus a Python function with a docstring and a test. Definitions (with formulas and qualifying rules such as 3.1 PA per team game) live in `context/metrics.md`, which serves as the single source both humans and the agent read. MVP set: standings (W, L, pct, GB, league and division, last-10, streak), batting leaders (AVG, OBP, SLG, OPS, HR, RBI, SB), pitching leaders (ERA, WHIP, K, W, SV, IP), player season lines, calculated advanced stats (§4), imported WAR, and average exit velocity, hard-hit rate and xwOBA. Season lines read the season tables; date-range questions and the calculated advanced stats read the Retrosheet tables. League leaders count only stats earned in that league, so queries keep team and league until the last step.

**Build order (M2, 2025 only):**
1. Lahman and Retrosheet games: season and game tables, `dim_players`, `dim_teams`, then checks 1–3.
2. Retrosheet plays and FanGraphs: profile `plays.csv`, load both, then check 4.
3. Savant: download, load and match games, then checks 5 and 6, then the size report.

Each step runs end to end before the next starts. If time runs short, M3 can start before step 3 is finished.

M2 builds basic standings (W, L, pct) and the player and team season lines, because validation needs them. Batting: G, PA, AB, R, H, 2B, 3B, HR, RBI, SB, CS, BB, SO, AVG, OBP, SLG, OPS. Pitching: G, GS, W, L, SV, IP, H, R, ER, HR, BB, SO, ERA, WHIP. Rates are calculated from summed counts, never by averaging per-game rates. M3 adds the leaderboards, the remaining standings columns, and the FanGraphs and Savant metrics.

## 9. Agent (M4)
Plan approved Dec 27, 2026. Code goes in `src/saber/agent/`; the chat is an **Ask** tab in the dashboard.

- **Loop:** our own small loop on the `anthropic` Python SDK (dependency approved), not the SDK's beta tool runner: ask Claude, run the tool it picked, send back the result, repeat until it answers. Owning the loop lets us record every SQL statement for display and stop after about 8 tool calls per question, which caps cost.
- **Model:** `claude-sonnet-5-6` at a low effort setting, with the API's automatic refusal fallback turned on. Chosen in M5 over `claude-sonnet-5-5` and `claude-haiku-5-5`: all three passed the golden set, and it made the fewest mistakes in supporting details. `SABER_AGENT_MODEL` switches it.
- **Modules:** `agent/prompt.py` assembles the system prompt, `agent/tools.py` holds the tools, `agent/sql_guard.py` the Tier 2 guard, `agent/loop.py` the loop; `app/chat.py` formats each answer's steps and `app/dashboard.py` draws the Ask tab. The agent is built fresh for each question, so edits to `context/` apply at once. The API ties a model's thinking to the prompt before it and can reject an older chat after such an edit; the loop then resends once, dropping the outdated thinking. The SDK is imported only when a question is asked, because importing it takes seconds.
- **Tier 1 tools** wrap the tested metric functions in `saber.metrics`, grouped so the model has few to choose from: `standings`, `leaders` (batting, pitching, advanced or Statcast; season or dates), `player_lines`, `team_lines`, `player_roles`, `seasons` (which are loaded, and their dates) and `find_player` (a name to Retrosheet IDs, every match listed, because hard rule 5 forbids joining on names). Preferred whenever a question maps to one.
- **Tier 2 tool:** `run_sql(query)`. Its own read-only DuckDB connection with external access off and configuration locked (so it can't read files such as `.env`); DuckDB's parser must find exactly one `SELECT` whose tables are all in `analytics`; at most 200 rows; stopped after about 10 seconds.
- **System prompt:** `context/agent.md`, then `glossary.md`, `metrics.md`, `schema.md` and `examples.md`, word for word, in that order, cached. Improving answers means editing markdown, not code.
- **Answers** name the source, state assumptions, give sample sizes beside rates, mention data gaps that affect the result, and ask when a term is not in the glossary. The app shows the SQL behind each answer.
- **Conversation memory:** each answered chat is saved as a JSON file in `data/chats/` (gitignored), with its steps, SQL, model and any rating, and can be reopened for follow-ups. Stopped and failed questions aren't saved.
- **Cost:** tool-call and answer-length caps per question, plus a spend limit in the Anthropic Console. The key is `ANTHROPIC_API_KEY` in `.env`.
- **Tests:** unit tests use a fake client, so `uv run pytest` makes no API calls; guard tests try every way around `run_sql`'s limits; a few real questions are run by hand, with the owner's OK, before merging.
- **Delivery:** three PRs: the context library, then the SQL guard and tools, then the loop and the Ask tab.
- **Claude connector (trial in M6, public in M13):** `saber mcp` runs `src/saber/mcp_server.py`, an MCP server that offers the same tools through `call_tool`, without `agent/loop.py`, so it makes no Claude API calls. The person's app then controls the model, the prompt and the number of tool calls, and the 8-call cap doesn't apply. It uses the MCP Python SDK (approved Dec 29, 2026) and talks to the app over standard input and output, on the owner's computer only.
  - **Rules:** an app may cut a connector's instructions (Claude Code keeps about 4,000 characters), so `context/connector.md` holds a short version and a `guide` tool returns the other `context/` files one at a time.
  - **Trial plan (approved Dec 29, 2026):** all 18 golden questions, three times each, asked through Claude Code (`claude -p`) on the owner's plan with Sonnet 5.6 at low effort and a one-line system prompt; our own agent rerun on the same `context/`; and about five questions asked by hand in Claude Desktop. Record guide reads and which answers used `run_sql`. The trial is done when the comparison is written up, and it is judged against M13's bar. If it falls short, one round of changes to the instructions and `guide`.

## 10. Testing and evals
- **Unit tests** on tiny hand-written CSV fixtures: parsing, idempotent reload, `stattype` and `gametype` filters, blanks kept as null, doubleheaders, cut-off and overlapping Savant files.
- **Validation checks** (M2): a fixed list; M2 is done when they pass. They run only when a loaded database exists (marked `@pytest.mark.data`).
  1. Final win-loss records agree between Lahman and Retrosheet for all 30 teams, and total wins equal total losses.
  2. Retrosheet game totals equal Lahman season totals for every team and player, for each shared stat.
  3. Every player and team in a season or game table has exactly one row in `dim_players` or `dim_teams`.
  4. FanGraphs home runs, walks and strikeouts match Lahman by player, and its FIP matches the published formula applied to Lahman's counts. Runs scored in `fct_plays` match the final scores, and its batting and pitching totals match the game tables for every player.
  5. Every Savant game matches one Retrosheet game, and home runs match by game.
  6. Every Savant and FanGraphs player matches `dim_players` or is listed as unmatched.
  7. Five team records and player seasons match values looked up on Baseball Reference. Looked up Dec 15, 2026 by a one-time script that followed `robots.txt` (a 3-second crawl delay); all five match.
  8. Calculated advanced stats match FanGraphs' published 2025 values, for batters with 100 or more PA and pitchers with 20 or more innings: wOBA, ISO, BABIP, BB% and K% within 0.001, BB/K and FIP within 0.01, wRC+ within 2. WPA within 0.10 wins on average and 0.75 at most for batters, and 0.07 and 0.70 for pitchers; each game's WPA adds up to half a win. A date range covering the season equals the season line. Added Dec 28, 2026, after M2.
  9. Our WAR is close to FanGraphs' for 2025. Pitchers with 20 or more innings: within 0.04 wins on average and 0.30 at most. Batters with 100 or more PA: within 0.06 and 0.65. Savant's fielders have the same outs as Retrosheet's, by day and position. The league totals are 430 for pitchers and 570 for batters.

  Any difference that remains is listed in the test with its reason. Expected values in this public repo are limited to a few facts, never exports. Checks skip with a clear message if a source's files are missing.
- **Golden set** (M5, approved Dec 28, 2026): 18 questions, listed below. Target: at least 15 correct (80%), and at least 2 of the 3 traps, reported separately. No golden question may match a worked example in `context/examples.md`, now or later, because that would test memory.
  - **Files:** `evals/golden.toml` holds each question, its must-haves and the reference columns the answer must state; its reference SQL is the file in `evals/sql/` named after its id. When several players or teams tie, the reference returns them all. Expected answers are calculated from the database when the eval runs, so none are committed.
  - **Correct** means the facts match the reference SQL and the answer meets the question's must-haves, such as "states a minimum". The style rules in `agent.md` (source named, assumptions stated, sample size shown) get a separate score and never fail an answer.
  - **Repeats:** every question runs three times and passes if at least two runs are right, because one run can be luck.
  - **Scoring:** code checks names and numbers. An AI judge answers yes or no for each must-have and style rule, and sees the question, the answer and the reference result.
  - **Trusting the judge:** the owner grades the first 18 answers (one per question) without seeing the judge's grades. The judge counts once it agrees on at least 16; until then, reword its instructions and compare again.
  - **Running it:** `saber eval`, with the code in `src/saber/evals/`. It calls the same agent as the Ask tab, and sends nothing without `--yes`. `--resume` finishes a stopped run, `--show` prints its scores and `--grade` lets the owner grade it. Full results go in `data/evals/` (gitignored), saved after each answer so a run can stop and resume; only summary scores are committed. `--only` picks questions by id.
  - **Through the connector (M6 trial):** `saber eval --connector` asks each question in Claude Code with only Saber's MCP server, no other tools or settings, and a one-line system prompt (`evals/connector.py`). It uses the owner's Claude plan, with the same guard against API spending as the judge. An answer counts only if Saber's server connected. The summary adds which guide topics were read and which questions used `run_sql`.
  - **Who pays:** the agent's answers use the Claude API. The judge, `claude-opus-5-6`, runs through Claude Code (`claude -p`) on the owner's Claude plan, with no tools and outside this repo's folder, so it doesn't read our instructions. `claude -p` bills the API whenever it finds an API key, so the runner removes `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` from its environment, and a test checks that. If the plan's limit is reached, the run pauses. `SABER_JUDGE=api` moves the judge to the API, but it never switches by itself. This suits private, local evals only: a public version would need the API.
  - **Checked Dec 28, 2026:** a script can call Opus through `claude -p`, and the call counts against the owner's plan with no API key involved. The runner stops if Claude Code ever reports an API key or paid extra usage. Ask the owner before any run that spends API money.

  | Kind | Questions |
  |---|---|
  | Tested metrics | Who led the AL in home runs? · How did the NL West finish? · Who had the best ERA in August? · How did Juan Soto hit in June? · Which pitcher had the most WAR? · What did Rafael Devers do for each of his teams? |
  | Agent writes SQL | Which team won the most games in doubleheaders? · What did batters hit against Paul Skenes with two strikes? · Which team hit the most grand slams? · Who had the most games with three or more hits? |
  | Two sources | Of the top 10 home run hitters, who had the highest average exit velocity? |
  | Follow-up | Who led the NL in steals? Then: And the AL? |
  | Two players, one name | How many home runs did Max Muncy hit? |
  | Should decline | How many career home runs does Aaron Judge have? · What was Shohei Ohtani's wRC+ at home? (Offer wOBA instead.) |
  | Traps | The three below |

  A question may be swapped, with the owner's approval, if its reference SQL shows it is ambiguous.
- **Trap questions** (M5): the obvious query runs without error but misleads. Checked against 2025 on Dec 28, 2026: for the first two, the obvious and careful queries name different players; for the third, so do two fair readings of "struggles".

  | Question | Misleading answer | To pass |
  |---|---|---|
  | Whose spin rate dropped most in the last 30 days of the season? | Ranks by the average of all pitches, which also falls when a pitcher throws fewer high-spin pitches | Compares each pitch type with itself, and names the same leader as the reference |
  | Who hits the ball hardest against curveballs? | A leader with only a few balls in play | States the 25-ball minimum, shows the count, and names the same leader |
  | Who struggles against high fastballs? | Never says what "high" and "struggles" mean | Defines both in a line, and names the same leader |

  Run them first without a rule about comparing like with like. If one fails, propose a fix to `context/`, then rerun the traps and some plain questions, to check that simple answers haven't started to hedge.

  Changed Dec 28, 2026 (owner): in the first full run the leader changed between runs in all three traps, because the agent chose its own definitions and minimums. `context/metrics.md` decision 18 now sets them, and the references and checks follow it, so a trap answer must name the reference's leader. The traps now mostly test whether the agent follows those rules, and less whether it notices the problem by itself.
- **Google comparison** (M11): the same wording goes to Google's AI Mode and to Saber as it normally runs. Each question states the season and any special definition, and both answers are graded against the same reference. It shows which gives better answers, not why, because the models and tools differ. Full answers stay in `data/evals/`; only summary scores are committed.
- **Studies** (S1 and S2):
  - **Score:** four parts, kept separate and also combined: decisions, contact, swing, and luck as a check. Each hitter is compared with his own normal. Exit velocity and expected stats are partly results, so they feed only the luck check.
  - **Labels, draft:** results and approach are each above, at or below the hitter's normal, which gives nine labels, plus "Too soon to tell". The study decides which survive. Each label gives its reason and uses only the hitter's data from before that day. In S1 the league averages behind it use other hitters' whole 2025 season; S2 fixes them before opening 2026.
  - **Stages:** (1) the score is stable from month to month; (2) it explains results in the same period without seeing them; (3) labels appear in a meaningful order more often than when each hitter's games are shuffled. Stop for the owner after each.
  - **Rules:** the owner approves a written plan, with pass marks, before any results. Every attempt is logged, failures included. Half the hitters are held back and checked once. A fresh AI reviewer tries to disprove the result.
  - **Tools:** DuckDB, pandas and Altair. scikit-learn needs the owner's approval, in a separate dependency group the app doesn't use. No notebooks, because they save data inside the file.
  - **Privacy:** the method and summary findings are public. Data and per-player results stay in `data/`, and a test fails if a data file or notebook is committed under `studies/`.

## 11. Configuration and secrets
`.env` (gitignored) holds `ANTHROPIC_API_KEY`, plus optional overrides such as `SABER_DATA_DIR`, `SABER_DB_PATH`, `SABER_AGENT_MODEL` and `SABER_JUDGE`. `.env.example` documents every variable with no real values.

## 12. Open questions
1. ~~Suspended games~~ Decided Dec 12, 2026: load them on the day they finished. Changed Dec 14, 2026: with no replay, count them on the date they started, as Retrosheet does (see §5).
2. ~~Boxscore vs live feed~~ Decided in M1: boxscore is enough. In four sampled games, its W/L/SV matched the live feed and its player lines summed to the team totals.
3. ~~Retrosheet fallback~~ Decided Dec 12, 2026: not needed for 2025. Changed Dec 14, 2026: Retrosheet is one of four sources and owns game and play data (see §4).
4. ~~Should `advance` also fetch?~~ Decided Dec 12, 2026: no. `advance` was dropped on Dec 14, 2026; `load` follows the same rule (see §6).
5. Live data: MLB's terms were read on Dec 30, 2026. They prohibit automated scripts, and the owner chose to script daily pulls for private use anyway. Player and game matching can reuse the Savant rules (§5). `backfill` never re-downloads a cached file, so live mode must re-fetch recent days.
6. ~~Lahman 2025 files~~ Changed Dec 14, 2026: Lahman owns season stats (see §4). Closed Dec 14, 2026: the license is CC BY-SA 3.0, and the 2025 files have the columns we need except PA, which is calculated (see §5).
7. ~~How far back should the history go?~~ Decided Dec 14, 2026: 2025 first, then back to 2015. Timing decided Dec 15, 2026: not until cloud hosting has been explored. Changed Dec 29, 2026: load 2015 to 2026 locally in M8, without waiting for hosting.
8. Is Retrosheet's 2026 file complete? It was listed on Dec 28, 2026; check it in M8. Lahman's 2026 release is due in early 2027 with a new structure, so its loader may need changes. The backfill doesn't wait for it.
9. ~~Team names, leagues and divisions~~ Changed Dec 14, 2026: they come from Lahman, so `reference/team_seasons.csv` is not needed.
10. ~~Franchise grouping~~ Closed Dec 14, 2026: not needed for one season. Use Lahman's franchise codes when history is added.
11. ~~How messy are older seasons?~~ Closed Dec 14, 2026: seasons before 2015 are out of scope.
12. ~~Will MLB allow scripted Savant downloads for personal use?~~ Decided Dec 14, 2026: the owner chose to script them for private use without asking first, accepting the terms risk (see §4).
13. ~~Does the owner have a FanGraphs membership, and does the export include the player ID?~~ Closed Dec 14, 2026: not needed while `saber fetch` works, and its files include the FanGraphs and MLB IDs (see §4).
14. ~~Should careers use Lahman's full history even though the other sources start in 2015?~~ Decided Dec 29, 2026: yes, for season totals. Advanced and Statcast stats start in 2015.
15. Where does the database live after the MVP? Changed Dec 29, 2026: local through M11, with compressed copies of the files. Choose cloud storage in M12, because daily updates shouldn't depend on a laptop being on. First test whether the sources allow downloads from a cloud server. This holds even though the [size report](SIZE_REPORT.md) finds 2015–2025 would fit locally (about 10 GB in all). Cloud options and costs are researched in [CLOUD_OPTIONS.md](CLOUD_OPTIONS.md).
16. What should the public version look like? Decided Dec 31, 2026: it is for people the owner invites, and strangers can't use the paid chat. A login key per person is the leaning, to settle in M13. Earlier notes: The owner wants one eventually (Dec 15, 2026); its form is open. Hosting the app is a separate question from where the database lives: options are the repo with a demo video, a hosted app reading a small read-only file of analytics tables (no raw tables) from object storage, or MotherDuck. Before anything goes public, check: whether each source's terms allow showing its data publicly (Retrosheet and Lahman allow it with credit, and Lahman's CC BY-SA also requires share-alike; MLB's terms for Savant and FanGraphs' terms are stricter than the private use approved in §4), how to cap the Anthropic API cost of a public chat agent (login, rate limits or a spending cap), and the agent's read-only safety (an M4 open question in PROGRESS.md). Decide with question 15, using the size report. Added Dec 29, 2026: the limit is $5 a month, free first. Current leaning: prebuilt pages for everything except live chat, which pauses at the limit. A Claude connector is planned beside the live chat (question 22).
17. ~~Can we calculate WAR closely enough?~~ Settled Dec 28, 2026: yes (§4). Decided Dec 29, 2026: WAR history starts in 2015, like everything else. M8 finds a fielding source for 2015 to 2017, because Savant's date filters start in 2018, and brings the owner the choice if none fits.
18. ~~How close should our WPA get to FanGraphs'?~~ Settled Dec 28, 2026: the limits are in §10, check 8. They come from one season, so look at them again when 2015–2024 are loaded.
19. **How do we get outside data on a recurring basis?** Enhancement the owner wants to pursue (noted Dec 28, 2026). Today each download is a command run by hand, set up for 2025's dates, and it depends on Savant and FanGraphs pages that could change or block scripts. We need something sturdier for two cases: adding past seasons, and following a season in progress once 2027 starts. It covers:
    - **Savant:** pitches, fielding runs and baserunning runs.
    - **FanGraphs:** whatever our own stats need, which is the yearly constants and the park factors. During a season these change, and early on they may be missing.

    Settle: a supported or licensed source for each input, and MLB's and FanGraphs' terms on automated scripts; which inputs we could calculate ourselves instead (constants and park factors come from play data); how to fetch recent days again after corrections, because a cached file is never replaced; season dates for every season, not only 2025; what to show when an input is late; and what runs it on a schedule. Added Dec 29, 2026: M7 designs this, M8 builds the in-season pipeline on 2026 and then covers past seasons. M12 runs the pipeline live. M7's approved design is in [INGEST_DESIGN.md](INGEST_DESIGN.md). FanGraphs stays the source of constants and park factors.
20. ~~Does the agent need a rule to compare like with like before calling a change real?~~ Settled Dec 28, 2026: yes, for changes in spin or speed (`context/metrics.md` decision 18). Without one, Sonnet 5.5 did compare like with like, but it picked different pitch types and minimums each time, so the leader changed.
21. Which website framework replaces Streamlit? Decide in M9 by building the same small page, such as a player card, in the top two. Compare free hosting, charts, phone support, how much Python is reused and how easy it is to maintain.
22. How should the public Claude connector work? Checked Dec 29, 2026: custom connectors work on every Claude plan, and Free allows one. ChatGPT's rules were unclear. Settle:
    - **Data rights, before anything goes public:** `run_sql` could hand Savant rows to strangers, and the brief says never to republish Savant or FanGraphs data. Which tables, tools and calculated stats can be public? WAR uses Savant data and wRC+ uses FanGraphs' constants.
    - **Quality:** the golden set tested our prompt, model and 8-call limit. How do we deliver the `context/` rules (about 100 KB) when the person's app may not follow a connector's instructions, and how do we test the answers? Trial result, Dec 30, 2026 ([CONNECTOR_TRIAL.md](CONNECTOR_TRIAL.md)): short instructions plus a `guide` tool passed 17 of 18 questions and 3 of 3 traps, against 18 and 3 for our own agent. Eight questions used `run_sql`, so test again once the public set of tools is settled.
    - **Hosting and abuse:** Saber still pays for hosting and queries, within the $5 a month limit. Requests come from Anthropic's servers, so limits by IP address won't separate people. Is a login or an overall cap needed?
    - **Audience:** do the first people the owner wants to try Saber already use Claude? If so, the public connector could move earlier, once data rights are settled.
23. What should Saber do with the approach study? Settle after S1: which labels survive, their names, and whether the score becomes a Saber stat with a glossary entry. After S2: whether any odds are shown, which would also change the "Predictions" rule in `context/agent.md`.
