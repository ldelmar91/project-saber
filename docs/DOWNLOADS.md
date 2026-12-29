# Download checklist

Where every file in `data/raw/` comes from, and how to check it. Only Lahman is always downloaded by hand. Counts are for the 2025 season, checked Dec 14–15, 2026.

Nothing in `data/` goes into git. Savant and FanGraphs files are for private use and must never be shared.

## Order
1. Download Lahman by hand (below).
2. Run `uv run saber fetch`. It downloads Retrosheet, Chadwick, FanGraphs, Savant's pitches and Savant's fielding, and skips files it already has. If it stops partway, run it again to resume.
3. If a site blocks the script, stop and use that source's section below. Don't change the script to get around the block.
4. Run `uv run saber load`, then compare its row counts with this page.
5. Run `uv run pytest -m data`.

## Lahman: always by hand
- **Page:** <https://sabr.org/lahman-database/>. Choose the comma-delimited (CSV) version, not the Access or SQL one. It opens a shared Box folder.
- **When:** once a year. A release covers every season, so the new one replaces all the old files.
- **Save to:** `data/raw/lahman/`, unzipped, with the original file names. Keep the readme, which holds the license.
- **Size:** 27 CSVs and a readme, about 42 MB.

Only these five files are loaded:

| File | Rows in the file | 2025 rows loaded |
|---|---:|---:|
| `Batting.csv` | 128,598 | 1,692 |
| `Pitching.csv` | 57,630 | 1,015 |
| `Fielding.csv` | 174,332 | 2,244 |
| `Teams.csv` | 3,614 | 30 |
| `People.csv` | 24,270 | 24,270 (loaded whole) |

## Fetched by script, with a fallback by hand

| Source | Saved in `data/raw/` as | Size | Rows loaded for 2025 |
|---|---|---:|---|
| Retrosheet | `retrosheet/2025/2025csvs.zip` | 10 MB | 193,767 plays; 295,661 rows in all |
| Chadwick | `chadwick/people-0.csv` to `people-f.csv` (16 files) | 68 MB | 528,405 people |
| FanGraphs | `fangraphs/2025/batting.csv` and `pitching.csv` | 8 MB | 1,470 batters, 873 pitchers |
| FanGraphs | `fangraphs/2025/constants.csv` and `park_factors.csv` | under 10 KB | 1 season, 30 teams |
| Savant | `savant/2025/<start>_<end>.csv` (39 files) | 488 MB | 712,528 pitches |

### Retrosheet
Download <https://www.retrosheet.org/downloads/2025/2025csvs.zip>. Leave it zipped.

### Chadwick Register
Download the 16 `people-*.csv` files from the `data` folder of <https://github.com/chadwickbureau/register>.

### FanGraphs
The only supported export is the one for paying members. **It hasn't been tried here**, and its column names may differ from the script's files, so expect to adjust the loader.

- **Page:** <https://www.fangraphs.com/leaders/major-league>, once for batting and once for pitching.
- **Filters:** season 2025 only, regular season, all teams, minimum playing time 0, one row per player with teams combined.
- **Columns needed by both files:** `Season`, `playerid`, `xMLBAMID`, `PlayerName`, `G`, `HR`, `BB`, `SO`, `WAR`
- **Batting also needs:** `PA`, `wOBA`, `wRC+`
- **Pitching also needs:** `IP`, `FIP`

The constants and park factors come from FanGraphs' Guts page. By hand, copy the 2025 rows into the two CSVs under the page's own column names:

- **Constants:** <https://www.fangraphs.com/tools/guts?type=cn>. Needs `Season`, `wOBA`, `wOBAScale`, `wBB`, `wHBP`, `w1B`, `w2B`, `w3B`, `wHR`, `R/PA`, `cFIP`. The page shows three decimals; the script saves more.
- **Park factors:** <https://www.fangraphs.com/tools/guts?type=pf&season=2025&teamid=0>. Needs `Season`, `Team`, `Basic (5yr)`.

### Savant
- **Page:** <https://baseballsavant.mlb.com/statcast_search>
- **Filters:** season 2025, regular season, player type pitcher, and the game dates for one file. Download the pitch-level details as CSV, with every column.
- **Dates:** five days per file, inclusive, from March 18 to September 28, 2025. The first file is `2025-03-18_2025-03-22.csv` and the last is `2025-09-24_2025-09-28.csv`. The loader expects these exact names.
- **Check:** every file must have fewer than 25,000 rows. Savant cuts results off there without a warning. The largest 2025 file has 22,604. If one reaches the limit, lower `DAYS_PER_FILE` in `src/saber/sources/savant.py`, which changes every file's dates.

### Savant fielding and baserunning
- **Pages:** <https://baseballsavant.mlb.com/leaderboard/fielding-run-value> and <https://baseballsavant.mlb.com/leaderboard/baserunning-run-value>
- **Command:** `uv run saber fetch --source savant_fielding`. One small CSV per day, grouped by position with no minimum, as `savant_fielding/2025/days/<date>.csv`, and one for the season's baserunning.
- **Check:** the fetch refuses a day unless all eight positions have the same number of outs. By hand it would take 195 downloads, so fix the script instead if it breaks.

## MLB schedule: already cached
`data/raw/schedule/` holds the 2025 schedule from M1, used only to match game IDs: 2,430 games, about 3 MB. `saber fetch` doesn't download it. If it is lost, `uv run saber backfill` gets it again, but also downloads 407 MB of box scores that nothing uses. Recheck MLB's terms first (design doc §4).

## Adding another season
Not yet. No history is added until cloud hosting has been explored (design doc §12.7). Savant is also set up only for 2025's dates, and the schedule needs a way to download without box scores.
