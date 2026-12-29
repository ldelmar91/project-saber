# Metric definitions

The Tier 1 metrics: what each one means, its formula, its source and who qualifies for its leaderboard. Humans and the agent both read this file, and every metric in `sql/metrics/` must match it. Changes need human approval (CLAUDE.md).

Status: **approved** (Dec 27, 2026; the calculated advanced stats and pitch-level questions Dec 28, 2026), including the decisions listed at the end.

## General rules
- **One source per stat in each answer** (design doc §4). Full seasons read the Lahman season tables (`$first_season`, `$last_season`), unless Lahman doesn't cover the season yet (decision 1). Date ranges read the Retrosheet game tables (`$start_date`, `$end_date`). The Savant metrics come only from their own table, and the calculated advanced stats always from Retrosheet's `fct_plays` (WAR from the WAR tables), for full seasons too.
- **"This season"** is the latest season loaded, never today's date.
- **Rates come from summed counts**, never from averaging per-game or per-stint rates. Sum each count on its own, because a blank in one column must not drop the row (design doc §5).
- **Divide safely.** A rate with a zero denominator is null, not zero, and null rates never rank.
- **Players roll up across stints.** A traded player has one line for MLB, built from all stints. Team splits keep the team.
- **League leaders count only stats earned in that league** (design doc §8). An AL leaderboard sums only AL stints. 119 players batted for teams in both leagues in 2025.
- **Ties share a rank** (`rank()`, so 1, 2, 2, 4), judged at the displayed precision. Leaderboards return the top N (default 10) plus anyone tied with the Nth.
- **Season leaderboards cover one season** (`$season`); date-range leaderboards cover `$start_date` to `$end_date`. Leaders over several seasons are career questions, which aren't answered while only 2025 is loaded.
- **Names, not codes.** Show `dim_players.player_name` and `dim_teams.team_name`.

## Qualifying
Rate-stat leaderboards list only qualified players. Counting-stat leaderboards (HR, RBI, SB, K, W, SV, IP, WAR, WPA) have no minimum.

| Who | Rule | Full 2025 season |
|---|---|---|
| Batters | 3.1 plate appearances per team game | 502 PA |
| Pitchers | 1 inning (3 outs) per team game | 162 IP (486 outs) |

- **Team games** are the games the player's team actually played: `fct_team_season.games` for a season, and the team's games between `$start_date` and `$end_date` in `fct_team_game` for a range. Never assume 162 (short seasons such as 2020).
- **Traded players** (decision 2, approved). MLB requires the full minimum however many teams a player was on, so use the most games played by any of the player's teams in the period. For a full season that is 162, matching MLB.
- Round the batting threshold to the nearest whole PA, as MLB does: a batter needs `plate_appearances >= round(3.1 * team_games)` (502.2 becomes 502). A pitcher needs `outs_pitched >= 3 * team_games`.
- The same rules qualify the calculated advanced stats and the Savant rate stats (such as wRC+, FIP, xwOBA and hard-hit rate), so one list of qualified players serves every leaderboard (decision 3, approved). Savant's own leaderboards use other minimums, so its top 10 may differ from ours.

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

**Standings by date (decision 19).** One row per team per calendar date, from the season's first game to the chosen date. It counts games as the standings do, so a suspended game counts on the day it started and a day off repeats the day before. A team that hasn't played yet is 0-0. Games above .500 is `W - L`. GB is measured from the division leader on that date. Only the dashboard's season chart uses it; for the standings on one date, use `standings`. The chart shows only once every team has played 10 games, and not for date ranges.

**Last wild-card spot by date (decision 20).** For each league and date, the wins minus losses of the lowest-ranked team holding a wild card that day, by the same rules as the standings table. It is the record WCGB is measured from for teams without a wild card. It is blank when teams tied for division leads hold every spot. Teams rank by Pct, so when they have played different numbers of games, a team's wins minus losses can be on the other side of this line from its place in the race; the ranking decides. Only the dashboard's wild-card season chart uses it; for the race on one date, use `standings`.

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

The calculated and Savant leaderboards follow the same rules; their sections below say how they differ.

## Team season lines
One row per season and team from `fct_team_season_totals`: W, L, Pct, runs, runs allowed and run differential, team batting (AVG, OBP, SLG, OPS, HR, SB) and pitching (IP, ERA, WHIP, K, SV), and errors. Team ERA uses the pitchers' earned runs (design doc §5).

## WAR
Saber's own, over any games, dates, teams or league. It follows FanGraphs' method, and FanGraphs' numbers only check it; they are never shown.

| Stat | Column | Formula |
|---|---|---|
| Batting WAR | `batter_war` | `sum(batter_war)` in `fct_batter_war_game` |
| Pitching WAR | `pitcher_war` | `sum(pitcher_war)` in `fct_pitcher_war_game` |
| Total WAR | `war` | the two added, before rounding; a missing side counts as zero |

- **Batting** adds up runs from hitting, steals, extra bases taken, position, fielding and a catcher's framing, plus a league adjustment and what an average player is worth over a replacement, then turns runs into wins. For 2025 it is 0.05 wins off FanGraphs' on average and 0.53 at most, for batters with 100 PA. Catchers are the least close, because the framing is our own estimate.
- **Pitching** starts from FIP with infield popups counted like strikeouts, takes out the runs his catchers' framing saved him, and adjusts for the park. It compares that with the league's average, turns runs into wins, and adds what an average pitcher is worth over a replacement. A reliever's is scaled by the leverage when he entered. For 2025 it is 0.02 wins off FanGraphs' on average and 0.2 at most, for pitchers with 20 innings.
- A counting stat: no qualifier. Shown and ranked to one place (`6.6`), highest first. Total WAR can differ by 0.1 from its rounded parts.
- **Dates** keep the season's leverage and runs per win, so the dates of a full season add up to the season. Extra bases taken are an estimate over dates, because Savant gives them only by season.
- `batter_war` is blank for a pitcher who never batted, ran or played another position.
- Design doc §4 has the details.

## Calculated advanced stats
Saber calculates these from Retrosheet's `fct_plays`, the same way for seasons, date ranges and splits (decision 13). The formulas are FanGraphs' published ones, and its published values only check ours: for 2025, every batter with 100 PA and pitcher with 20 innings is within 0.001 for wOBA, ISO, BABIP, BB% and K%, 0.01 for FIP and BB/K, and 2 for wRC+. WPA only comes close, because FanGraphs' win-expectancy tables are licensed: 0.08 wins off on average and 0.59 at most for those batters, 0.05 and 0.57 for those pitchers. The constants are in `season_constants`, the park factors in `park_factors` and the league averages in `league_baselines`.

| Stat | Column | Formula | Shown |
|---|---|---|---|
| wOBA | `woba` | `(walk_weight*(BB - IBB) + hit_by_pitch_weight*HBP + single_weight*1B + double_weight*2B + triple_weight*3B + home_run_weight*HR) / (AB + BB - IBB + SF + HBP)` | `.418` |
| wRC+ | `wrc_plus` | `100 * ((wOBA - league_woba) / woba_scale + runs_per_plate_appearance * (2 - park_factor)) / wrc_per_plate_appearance` | `172` |
| ISO | `isolated_power` | `(2B + 2*3B + 3*HR) / AB` | `.340` |
| BABIP | `babip` | `(H - HR) / (AB - SO - HR + SF)` | `.315` |
| BB%, K% | `walk_rate`, `strikeout_rate` | `100 * BB / PA`, `100 * SO / PA` | `15.0%` |
| BB/K | `walks_per_strikeout` | `BB / SO` | `0.58` |
| WPA | `wpa`, `pitcher_wpa` | `sum(win_probability_added)` in `fct_play_wpa` by `credited_player_id`; the same sum by `pitcher_id`, sign reversed | `5.72` |
| FIP | `fip` | `(13*HR + 3*(BB + HBP) - 2*SO) / IP + fip_constant`. BB includes intentional walks. | `2.36` |
| BABIP (pitching) | `pitcher_babip` | `(H - HR) / (BF - BB - HBP - SO - HR)`, FanGraphs' version for pitchers | `.325` |
| BB%, K% (pitching) | `pitcher_walk_rate`, `pitcher_strikeout_rate` | `100 * BB / BF`, `100 * SO / BF` | `33.0%` |

- **wRC+ is worked out for each team a player batted for**, with that team's park factor and league, then averaged by plate appearances.
- **WPA** adds up how each play moved the team's chance of winning, from `win_expectancy`, which assumes two equal teams and is adjusted for the home park. The batter gets the credit on a plate appearance, the runner on other plays, and the pitcher the opposite. Fielders get none, so a pitcher is charged for his team's errors.
- **WPA is a total**: no qualifier, and highest first. It can be added up over any set of plays, home and road included. A player can have WPA with no plate appearance, such as a pinch-runner. A two-way player's batting and pitching WPA stay separate.
- **A season's constants apply to every date range and split in it.** So 100 in wRC+ always means an average hitter over that whole season, not an average hitter in those dates or against those pitchers.
- **Home and road splits: no wRC+.** The park factor is already halved, because half of a player's games are at home, so it is wrong for either half alone. Use wOBA.
- **Outs for FIP** include runners put out on the bases: `sum(outs_after - outs_before)` over every play, not only plate appearances.
- **Order.** FIP, a pitcher's BABIP and BB%, and a batter's K% rank lowest first; the rest highest first.
- **Qualifying**, for all but WAR and WPA, follows the same rules as every rate stat: plate appearances for batting stats and outs pitched for pitching stats, from the season totals tables for a season and from Retrosheet for a date range. Split queries have no minimum, so always show PA or innings.
- **Leagues and teams.** Leaderboards take `MLB`, `AL` or `NL`, and lines take `$by_team`, because every play has a team.
- Rows have `source = 'retrosheet'` for these stats (WAR also uses Savant). Season rows add `counts_source`, naming where the PA, innings and ERA beside them came from.

Metrics: `advanced_season_line` (`$first_season`, `$last_season`) and `advanced_line_by_dates` (`$start_date`, `$end_date`), both with `$by_team`; `advanced_leaders` (`$season`) and `advanced_leaders_by_dates` (`$start_date`, `$end_date`), both with `$stat`, `$league` and `$limit`. All four have the three WAR stats.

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

**Whiff rate (decision 17).** Misses divided by swings, as a percent to one place, by Savant's rule. A miss is a `pitch_description` of `swinging_strike`, `swinging_strike_blocked`, `foul_tip`, `missed_bunt` or `bunt_foul_tip`. A swing is a miss, `foul`, `foul_bunt` or `hit_into_play`. FanGraphs' contact rates don't count foul tips as misses, so they imply about 2 points fewer. It has no Tier 1 metric yet, so the agent calculates it from `fct_pitches`, always shows the number of swings, and states the minimum it chose.

## Pitch-level questions
**Decision 18.** Standard readings and minimums for questions answered from `fct_pitches`, so the same question gets the same answer each time. They are our choices, not official standards.

- **Curveball** is `pitch_type in ('CU', 'KC', 'CS')`.
- **High fastball** is `pitch_type = 'FF'` with `plate_z_feet` at or above the bottom of the zone plus two-thirds of its height (`strike_zone_bottom_feet` and `strike_zone_top_feet`).
- **Struggling against a pitch** means a high whiff rate. Offer xwOBA as another reading.
- **Hitting a pitch hardest** means average exit velocity without bunts. Show the count of tracked balls behind it.
- **Full-season minimums:** 100 swings for whiff rate, 25 tracked balls in play for exit velocity.
- **A change in spin or speed** compares each pitch type with itself, then averages the changes, weighted by pitches in the later period. Count only types with 25 or more measured pitches in each period, and pitchers with 100 or more of those in each.
- **If fewer than 10 players qualify,** halve the minimum and say so. For part of a season, choose a smaller minimum and say so.
- Always state the minimum. If the user gives their own definition or minimum, use that.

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
4. ~~FanGraphs' WAR leaderboards MLB-wide only.~~ Replaced by decision 16.
5. **Standings by division, league and MLB, with the wild card. Approved Dec 27, 2026.** Ties shown as ties, no tiebreakers (owner's choice).
6. **Batting, pitching and total WAR leaderboards. Approved Dec 27, 2026.** Since decision 16 all three are Saber's.
7. **Statcast naming and lines by team. Approved Dec 27, 2026.**
8. **Player roles from MLB's two-way rule. Approved Dec 27, 2026.**
9. **Runs in the standings. Approved Dec 27, 2026.** `standings` adds `runs_scored`, `runs_allowed` and `run_differential` (scored minus allowed), summed from Retrosheet's `fct_team_game` over the same games as W and L, for full seasons and date ranges alike.
10. **Team codes beside team names. Approved Dec 27, 2026.** Rows that name a team also carry its code, `dim_teams.bbref_team_id` (Baseball-Reference's codes: NYY, LAD, KCR): `team_code` beside `team_name` in standings and team lines, and `team_codes` beside `teams` in player lines and leaderboards ("ARI, SEA", in the same order as `teams`). This narrows the general rule "Names, not codes": names stay in every row, and the dashboard shows codes in table columns, where space is short, and names in pickers and headings.
11. **IP and ERA beside FIP. Approved Dec 27, 2026.** `advanced_season_line` and `advanced_leaders` add `innings_pitched` (from `outs_pitched`, shown as whole innings plus thirds) and `earned_run_average`, both from the season totals tables that `counts_source` already names. ERA's source is `counts_source`, and answers say so ("ERA and innings from Lahman"). Comparing ERA with FIP shows how much luck and defense helped.
12. **Pitches on Statcast leaderboards. Approved Dec 27, 2026.** `savant_leaders` and `savant_leaders_by_dates` add `pitches` (seen by a batter, thrown by a pitcher), as the line metrics already do, so leaderboards and cards show the same sample.
13. **Calculated advanced stats. Approved Dec 28, 2026.** wOBA, wRC+, FIP, ISO, BABIP, BB%, K% and BB/K come from Retrosheet's plays for seasons, dates and splits alike. Splits keep the season's constants and league average, home and road splits get no wRC+, and pitchers get FIP, BABIP, BB% and K%.
14. **WPA. Approved Dec 28, 2026.** `wpa` and `pitcher_wpa` come from `fct_play_wpa`, for seasons, dates and splits alike. The table behind it is adjusted for the home park, runners get credit for plays that aren't plate appearances, and leaderboards have no minimum.
15. **Pitching WAR is Saber's own. Approved Dec 28, 2026.** `pitcher_war` replaces FanGraphs' pitching WAR, for seasons, dates, leagues and teams.
16. **Batting and total WAR are Saber's own. Approved Dec 28, 2026.** `batter_war` and `war` replace FanGraphs', for seasons, dates, leagues and teams, with no minimum. FanGraphs' WAR isn't shown anywhere.
17. **Whiff rate by Savant's rule. Approved Dec 28, 2026.** Foul tips and missed bunts are misses, and every bunt attempt is a swing. Checked against Savant's 2025 leaderboards.
18. **Standard readings and minimums for pitch-level questions. Approved Dec 28, 2026.** Curveballs, high fastballs, minimums, and changes in spin or speed. Before this, the agent chose its own each time and the leader could change between answers.
19. **Standings by date. Approved Dec 29, 2026.** For the season chart: wins minus losses by day, from Retrosheet, with GB from the division leader on each date.
20. **Last wild-card spot by date. Approved Dec 29, 2026.** For the wild-card season chart: the record of the last team holding a spot each day, by decision 5's rules.
