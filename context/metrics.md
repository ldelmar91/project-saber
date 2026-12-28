# Metric definitions

The Tier 1 metrics: what each one means, its formula, its source and who qualifies for its leaderboard. Humans and the agent both read this file, and every metric in `sql/metrics/` must match it. Changes need human approval (CLAUDE.md).

Status: **approved** (Dec 27, 2026), including the twelve decisions listed at the end.

## General rules
- **One source per stat in each answer** (design doc §4). Full seasons read the Lahman season tables (`$first_season`, `$last_season`), unless Lahman doesn't cover the season yet (decision 1). Date ranges read the Retrosheet game tables (`$start_date`, `$end_date`). FanGraphs and Savant metrics come only from their own tables.
- **"This season"** is the latest season loaded, never today's date.
- **Rates come from summed counts**, never from averaging per-game or per-stint rates. Sum each count on its own, because a blank in one column must not drop the row (design doc §5).
- **Divide safely.** A rate with a zero denominator is null, not zero, and null rates never rank.
- **Players roll up across stints.** A traded player has one line for MLB, built from all stints. Team splits keep the team.
- **League leaders count only stats earned in that league** (design doc §8). An AL leaderboard sums only AL stints. 119 players batted for teams in both leagues in 2025.
- **Ties share a rank** (`rank()`, so 1, 2, 2, 4), judged at the displayed precision. Leaderboards return the top N (default 10) plus anyone tied with the Nth.
- **Season leaderboards cover one season** (`$season`); date-range leaderboards cover `$start_date` to `$end_date`. Leaders over several seasons are career questions, which aren't answered while only 2025 is loaded.
- **Names, not codes.** Show `dim_players.player_name` and `dim_teams.team_name`.

## Qualifying
Rate-stat leaderboards list only qualified players. Counting-stat leaderboards (HR, RBI, SB, K, W, SV, IP, WAR) have no minimum.

| Who | Rule | Full 2025 season |
|---|---|---|
| Batters | 3.1 plate appearances per team game | 502 PA |
| Pitchers | 1 inning (3 outs) per team game | 162 IP (486 outs) |

- **Team games** are the games the player's team actually played: `fct_team_season.games` for a season, and the team's games between `$start_date` and `$end_date` in `fct_team_game` for a range. Never assume 162 (short seasons such as 2020).
- **Traded players** (decision 2, approved). MLB requires the full minimum however many teams a player was on, so use the most games played by any of the player's teams in the period. For a full season that is 162, matching MLB.
- Round the batting threshold to the nearest whole PA, as MLB does: a batter needs `plate_appearances >= round(3.1 * team_games)` (502.2 becomes 502). A pitcher needs `outs_pitched >= 3 * team_games`.
- The same rules qualify the FanGraphs and Savant rate stats (wRC+, wOBA, FIP, xwOBA, exit velocity, hard-hit rate), so one list of qualified players serves every leaderboard (decision 3, approved). Savant's own leaderboards use other minimums, so its top 10 may differ from ours.

## Standings
One row per team, grouped by league and division. Source: Retrosheet's `fct_team_game` joined to `fct_games`, for full seasons and date ranges alike (decision 1). Last 10, streak and standings as of a date always need Retrosheet's `fct_team_game` joined to `fct_games`.

| Column | Definition |
|---|---|
| W, L | Wins and losses. 2025 has no ties. |
| Pct | `W / (W + L)`, shown to three places (`.574`). |
| GB | Games behind the division leader: `((leader W - W) + (L - leader L)) / 2`. The leader shows `-`. Shown in halves (`3.5`). |
| Last 10 | W-L over the team's last 10 games on or before the end of the period. |
| Streak | `W3` or `L2`: the run of identical results ending with the team's last game. |

Games are ordered by `game_date`, then `fct_games.game_number`, so doubleheaders sort correctly. The division leader has the best Pct; with equal Pct, both show `-`. Tiebreakers for playoff seeding are out of scope.

**Standings by group and the wild card (decision 5).** `standings` takes `$group_by`: `division` (the default, as above), `league` or `mlb`. GB is measured from the best record in that group, with the same formula. With `league`, rows also carry the wild-card race, as MLB.com shows it:

| Column | Definition |
|---|---|
| Division leader | The team with the best record in its division. Teams tied for the lead are all leaders and are marked tied. One of them would really be a wild card, so each extra co-leader takes one of the three wild-card spots (2025 AL: the Yankees and Blue Jays tied at 94-68, leaving two spots). |
| WC rank | The other teams in the league, ranked by Pct with `rank()`, so tied teams share a rank. The top three hold a wild card; every team tied for the last spot also holds one, marked tied. |
| WCGB | For a wild-card team, games ahead of the best team without one, shown `+4.0`. For a team without one, games behind the last wild-card team. Same formula as GB. Division leaders show nothing. |

Ties are shown as ties; MLB's tiebreakers (head-to-head first) are not applied, so a tie at the cutoff can list four wild-card teams.

## Season lines
One row per player, or per player and team when split by team. Full seasons read `fct_batting_season_totals` and `fct_pitching_season_totals`, which hold Lahman's or Retrosheet's totals as `analytics.season_sources` says (decision 1); date ranges read `fct_batting_game` and `fct_pitching_game`.

**Batting:** G, PA, AB, R, H, 2B, 3B, HR, RBI, SB, CS, BB, SO, AVG, OBP, SLG, OPS.
**Pitching:** G, GS, W, L, SV, IP, H, R, ER, HR, BB, SO, ERA, WHIP.

The Lahman PA is `AB + BB + HBP + SH + SF` and misses times reached on catcher's interference (88 in 2025). The Retrosheet PA includes them, so a date range covering the whole season can be a little higher. That difference is expected.

## Batting formulas
| Stat | Formula | Qualifier |
|---|---|---|
| AVG | `H / AB` | yes |
| OBP | `(H + BB + HBP) / (AB + BB + HBP + SF)` | yes |
| SLG | `TB / AB`, where `TB = H + 2B + 2*3B + 3*HR` | yes |
| OPS | `OBP + SLG`, each from summed counts | yes |
| HR, RBI, SB | sums | no |

Rate stats show three places without the leading zero (`.312`), OPS included (`.912`, or `1.036`).

## Pitching formulas
| Stat | Formula | Qualifier |
|---|---|---|
| ERA | `27 * ER / outs_pitched` | yes |
| WHIP | `3 * (BB + H) / outs_pitched` (walks include intentional walks; hit batters do not count) | yes |
| K | sum of `pitcher_strikeouts` | no |
| W, SV | sums | no |
| IP | `outs_pitched / 3`; shown as whole innings plus thirds, so 487 outs show as `162.1` | no |

ERA and WHIP show two places. Ranking by IP uses outs, never the displayed `162.1`.

## Leaderboards
Season leaderboards read the season totals tables; date-range leaderboards read the Retrosheet game tables. Each takes a stat, a league (`MLB`, `AL` or `NL`) and a limit, and returns rank, player, teams, the stat's `value` and the counts behind it.

| | Stats | Order |
|---|---|---|
| Batting | AVG, OBP, SLG, OPS (qualified); HR, RBI, SB | highest first |
| Pitching | ERA, WHIP (qualified) | lowest first |
| Pitching | K, W, SV, IP | highest first |

For IP, `value` is outs pitched, so 162.1 innings rank as 487 outs; show the `innings_pitched` column.

The FanGraphs and Savant leaderboards follow the same rules; their sections below say how they differ.

## Team season lines
One row per season and team from `fct_team_season_totals`: W, L, Pct, runs, runs allowed and run differential, team batting (AVG, OBP, SLG, OPS, HR, SB) and pitching (IP, ERA, WHIP, K, SV), and errors. Team ERA uses the pitchers' earned runs (design doc §5).

## FanGraphs metrics
Imported as published, season only. They can't answer a date-range question; the agent says so.

| Stat | Table | Notes |
|---|---|---|
| WAR | `fwar` in both advanced tables | Called fWAR, because Baseball-Reference's WAR differs. A two-way player's WAR is batting plus pitching. Counting stat: no qualifier. |
| wOBA | `fct_advanced_batting_season.woba` | Null for players who never batted. |
| wRC+ | `fct_advanced_batting_season.wrc_plus` | 100 is league average. |
| FIP | `fct_advanced_pitching_season.fip` | FanGraphs' formula: `(13*HR + 3*(BB + HBP - IBB) - 2*K) / IP + constant`. Check 4 shows our Lahman counts reproduce it. |

FanGraphs gives one row per player for the season, so these leaderboards are MLB-wide only (decision 4, approved).

Shown as FanGraphs shows them, and ranked at that precision: fWAR one place (`9.4`), wOBA three (`.418`), wRC+ a whole number (`172`), FIP two (`2.36`). WAR, wOBA and wRC+ rank highest first, FIP lowest first. wOBA and wRC+ qualify on plate appearances, FIP on outs pitched, both from the season totals tables. Rows have `source = 'fangraphs'` and a `counts_source` naming where the plate appearances and outs came from.

Metrics: `advanced_season_line` (one row per season and player: batting, pitching and total fWAR, wOBA, wRC+, FIP) and `advanced_leaders` (`$season`, `$stat`, `$limit`).

**Batting and pitching fWAR leaderboards (decision 6).** `advanced_leaders` also takes `batting_fwar` and `pitching_fwar`, ranked highest first with no qualifier, like `fwar`. Batting leaders use batting fWAR, pitching leaders pitching fWAR, so a two-way player appears on both; his total stays `fwar`, the sum of the two.

**FanGraphs by team.** FanGraphs can't be split by team: a traded player's row covers every team he played for. A list of one team's players shows that full-season row, names all his teams, and says so.

## Statcast metrics (from Baseball Savant)
Statcast is MLB's tracking system; Baseball Savant is the MLB site that publishes its data, and our files come from there. The dashboard and the agent call these **Statcast** stats and name the source "Statcast, via Baseball Savant". The tables, metric names and `source = 'savant'` stay as they are.
From `fct_pitches`, for batters (`batter_id`) or for pitchers allowed (`pitcher_id`). They work for seasons and date ranges, because every pitch has a date. Checked against Savant's leaderboards for every 2025 player (design doc §5).

| Stat | Formula | Notes |
|---|---|---|
| xwOBA | `sum(expected_woba_value) / sum(expected_woba_denominator)` | Leaves out catcher's interference. Three places. |
| Average exit velocity | `avg(exit_velocity) filter (where not is_bunt)` | Balls in play only, without bunts. One place, mph. |
| Hard-hit rate | `sum(is_hard_hit) / count(*) filter (where pitch_result = 'in_play')` | 95 mph or more, over all balls in play, tracked or not. Percent, one place. |

- **Role.** Every Savant metric takes `$role`: `batter` for a batter's own contact (credited to the batting team), `pitcher` for what a pitcher allowed (credited to the fielding team).
- **Order.** Batters rank highest first; pitchers rank lowest first, because lower is better for what they allowed.
- **Qualifying** uses the same counts as every other rate stat: plate appearances or outs pitched from the season totals tables for a season, and from the Retrosheet game tables for a date range, never Savant's own counts. A batter just short for the season by Lahman's PA can qualify for the same dates by Retrosheet's, which include catcher's interference (Addison Barger in 2025: 501 and 502).
- **Leagues.** Savant leaderboards take `MLB`, `AL` or `NL`, like the batting and pitching ones, and count only pitches for that league's teams, because every pitch has a team.
- Rows have `source = 'savant'`; leaderboards add `counts_source` for the qualifying counts.

Metrics: `savant_season_line` (`$first_season`, `$last_season`, `$role`), `savant_line_by_dates` (`$start_date`, `$end_date`, `$role`), `savant_leaders` (`$season`) and `savant_leaders_by_dates` (`$start_date`, `$end_date`), each leaderboard with `$role`, `$stat`, `$league` and `$limit`.

**Statcast lines by team (decision 7).** Both line metrics take `$by_team`, like the batting and pitching lines: one row per player and team, where the team is the batting team for batters and the fielding team for pitchers.

**Volume on pitcher leaderboards.** Statcast pitcher leaderboards also return `innings_pitched` (outs shown as whole innings plus thirds), so a reader can see how far past the qualifier each pitcher is.

## Player roles
**Decision 8.** Metric `player_roles` (`$season`): one row per player who appeared that season, with `role` = `two_way`, `pitcher` or `batter`. It decides which lines a player's card shows first; it is not a stat.

- **Two-way** follows MLB's two-way player rule: at least 20 innings pitched (60 outs) and at least 20 games with 3 or more plate appearances, in that season or the season before (when it is loaded). In 2025 only Shohei Ohtani qualifies.
- **Otherwise** a player is a pitcher if he pitched in more games than he had a plate appearance in, and a batter if not. Position players who pitched in a blowout (66 in 2025) are batters; pitchers who batted a few times in interleague games are pitchers.
- Judged on the whole season, never on a date range, so a player's role doesn't change with the dates picked.
- Source: the Retrosheet game tables, which count games with 3 or more PA. MLB counts games as a position player or DH; with the universal DH a pitcher rarely bats 3 times, so the two agree.

## Decisions for the owner
1. **Source priority for season totals. Approved Dec 27, 2026** (design doc §4). Lahman comes out once a year, months after the season (2025 was released Jan 2, 2026), and may miss part of a season. Retrosheet comes out sooner and can rebuild most season totals from its game lines. So:
   - **Standings always come from Retrosheet**, for full seasons too. Last 10, streak and "as of" dates need it anyway, and check 1 shows its records match Lahman's for all 30 teams in 2025.
   - **Player and team season totals prefer Lahman and fall back to Retrosheet** for a season Lahman doesn't fully cover. One flag per season decides it: `analytics.season_sources.lahman_complete` is true when Lahman has every team in Retrosheet's season, each with at least as many games. A missing team or a partial release makes it false, and that season's totals are then summed from the Retrosheet game tables. Three totals tables apply the flag once, and every season metric reads them instead of deciding for itself.
   - **The choice is made per season, never per player or per stat**, so one answer never mixes sources. The answer names the source it used.
   - **Not covered by the fallback:** fielding, and the team and player tables (`dim_teams`, `dim_players`), which come from Lahman today. A season with no Lahman release would need them built from Retrosheet and the Chadwick Register. That is a separate schema change, for when a 2026 season is loaded.
   - Retrosheet isn't live either: it publishes after the season ends. Stats during a season in progress would need the MLB Stats API, which stays out until live data is needed.
2. **Traded players' qualifying. Approved Dec 27, 2026.** The most games played by any of the player's teams in the period (162 for a full season, as MLB does).
3. **One qualifier for every rate stat. Approved Dec 27, 2026.** FanGraphs and Savant included, so "qualified" means one thing everywhere.
4. **FanGraphs leaderboards MLB-wide only. Approved Dec 27, 2026.** FanGraphs combines a traded player's stints and doesn't split its stats by league.
5. **Standings by division, league and MLB, with the wild card. Approved Dec 27, 2026.** Ties shown as ties, no tiebreakers (owner's choice).
6. **Batting and pitching fWAR leaderboards. Approved Dec 27, 2026.** Total fWAR stays.
7. **Statcast naming and lines by team. Approved Dec 27, 2026.**
8. **Player roles from MLB's two-way rule. Approved Dec 27, 2026.**
9. **Runs in the standings. Approved Dec 27, 2026.** `standings` adds `runs_scored`, `runs_allowed` and `run_differential` (scored minus allowed), summed from Retrosheet's `fct_team_game` over the same games as W and L, for full seasons and date ranges alike.
10. **Team codes beside team names. Approved Dec 27, 2026.** Rows that name a team also carry its code, `dim_teams.bbref_team_id` (Baseball-Reference's codes: NYY, LAD, KCR): `team_code` beside `team_name` in standings and team lines, and `team_codes` beside `teams` in player lines and leaderboards ("ARI, SEA", in the same order as `teams`). This narrows the general rule "Names, not codes": names stay in every row, and the dashboard shows codes in table columns, where space is short, and names in pickers and headings.
11. **IP and ERA beside FIP. Approved Dec 27, 2026.** `advanced_season_line` and `advanced_leaders` add `innings_pitched` (from `outs_pitched`, shown as whole innings plus thirds) and `earned_run_average`, both from the season totals tables that `counts_source` already names. ERA is not a FanGraphs stat: its source is `counts_source`, and answers say so ("FanGraphs; ERA and innings from Lahman"). Comparing ERA with FIP shows how much luck and defense helped.
12. **Pitches on Statcast leaderboards. Approved Dec 27, 2026.** `savant_leaders` and `savant_leaders_by_dates` add `pitches` (seen by a batter, thrown by a pitcher), as the line metrics already do, so leaderboards and cards show the same sample.
