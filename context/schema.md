# Schema: the analytics tables

Every table the agent's own SQL may read (Tier 2), with its grain, key, source and columns. Only the `analytics` schema can be queried. Stat meanings live in `glossary.md` and formulas in `metrics.md`; this file says where the counts are and how to join them. Changes need human approval (CLAUDE.md).

Status: **draft** for review (Dec 27, 2026). The tables behind the calculated advanced stats are **approved** (Dec 28, 2026).

## Rules for every query
- **Join players on `player_id`** (the Retrosheet ID, such as `judga001`) and teams on `team_id` (Retrosheet's code, such as `NYA`). Never join on names: in 2025 two players are called Max Muncy. To find a player by name, use the `find_player` tool or `dim_players.player_name`, then use the ID.
- **Join `dim_teams` on `(season, team_id)`**, because names, leagues and divisions change over time.
- **Key games on `game_id`** (Retrosheet's `gid`, such as `CHN202503180`). Never identify a game by date and teams: doubleheaders share both.
- **Join pitches to plays on `(game_id, play_number)`**, never on `at_bat_number`.
- **Counts only.** Fact tables hold counts; calculate rates from summed counts, never by averaging rates. Sum each column on its own, because a null in one column drops the whole row from `sum(a + b)`.
- **A null is unknown, not zero.** Never replace it with 0.
- **Season totals come from the `*_season_totals` tables**, which follow `season_sources`. Don't choose between Lahman and Retrosheet yourself, and don't add Lahman's season tables to Retrosheet's game tables.
- **Date ranges come from the game tables** (`fct_team_game`, `fct_batting_game`, `fct_pitching_game`), filtered on `game_date`.
- **"This season" is the latest season loaded**: `select max(season) from analytics.season_sources`. Never use today's date.
- **Show names, not IDs**: join `dim_players.player_name` and `dim_teams.team_name` (with `bbref_team_id` as the short code) at the end.

## Which table answers what
| Question | Table |
|---|---|
| A player's or team's full-season totals | `fct_batting_season_totals`, `fct_pitching_season_totals`, `fct_team_season_totals` |
| Anything over a date range, or by game | `fct_batting_game`, `fct_pitching_game`, `fct_team_game`, with `fct_games` |
| Situations: runners on, count, inning, score, matchups | `fct_plays` |
| Pitch types, speed, spin, exit velocity, expected stats | `fct_pitches` |
| WAR | `fct_advanced_batting_season`, `fct_advanced_pitching_season` |
| wOBA, wRC+, FIP and the other advanced stats, in a split the tools don't offer | calculated from `fct_plays` with `season_constants`, `park_factors` and `league_baselines` |
| WPA in a split the tools don't offer, or the plays that swung a game most | `fct_play_wpa`, joined to `fct_plays` |
| The chance of winning from a game situation | `win_expectancy` |
| Fielding | `fct_fielding_season` |
| Final standings place, postseason results, attendance | `fct_team_season` |
| What is loaded, and known gaps | `season_sources`, `source_coverage` |

## Dimensions

### dim_players
- **Grain:** one row per player with a batting, pitching or fielding line in a loaded season. **Key:** `player_id`.
- **Source:** Lahman for names and facts; the Chadwick Register for other sources' IDs.
- **Columns:** `player_id`, `lahman_player_id`, `mlb_id`, `fangraphs_id`, `bbref_id`, `player_name`, `first_name`, `last_name`, `bats` (`R`, `L` or `B` for both), `throws`, `height_inches`, `weight_pounds`, `birth_date`, `birth_country`, `debut_date`.

### dim_teams
- **Grain:** one row per team per season. **Key:** `(season, team_id)`.
- **Source:** Lahman.
- **Columns:** `season`, `team_id`, `team_name`, `league` (`AL` or `NL`), `division` (`East`, `Central` or `West`), `franchise_id`, `lahman_team_id`, `bbref_team_id` (the short code shown to readers: `NYY`, `LAD`, `KCR`), `ballpark`.
- **Notes:** `team_id` differs from Lahman's code only for the Angels in 2025 (`ANA`, not `LAA`).

## Season totals (read these for full seasons)

### fct_batting_season_totals
- **Grain:** one row per season, player and team. **Key:** `(season, player_id, team_id)`.
- **Source:** the one `season_sources` names for the season, in `source` (`lahman` or `retrosheet`).
- **Columns:** `season`, `player_id`, `team_id`, `league`, `team_order`, `source`, `games`, `plate_appearances`, `at_bats`, `runs`, `hits`, `doubles`, `triples`, `home_runs`, `runs_batted_in`, `stolen_bases`, `caught_stealing`, `walks`, `intentional_walks`, `strikeouts`, `hit_by_pitch`, `sacrifice_hits`, `sacrifice_flies`, `grounded_into_double_plays`.
- **Notes:** a traded player has a row per team; add them up for his season. `team_order` numbers his teams in the order he joined them. `league` is that team's league, so an AL-only total sums only AL rows. Lahman's `plate_appearances` miss times reached on catcher's interference (88 in 2025).

### fct_pitching_season_totals
- **Grain:** one row per season, player and team. **Key:** `(season, player_id, team_id)`.
- **Source:** as `season_sources` names, in `source`.
- **Columns:** `season`, `player_id`, `team_id`, `league`, `team_order`, `source`, `games`, `games_started`, `games_finished`, `complete_games`, `wins`, `losses`, `saves`, `outs_pitched`, `batters_faced`, `hits_allowed`, `runs_allowed`, `earned_runs`, `home_runs_allowed`, `walks_allowed`, `intentional_walks_allowed`, `pitcher_strikeouts`, `hit_batters`, `wild_pitches`, `balks`, `sacrifice_hits_allowed`, `sacrifice_flies_allowed`.
- **Notes:** innings are `outs_pitched / 3`; ERA and WHIP formulas are in `metrics.md`. No shutouts here; use `fct_pitching_season` for them.

### fct_team_season_totals
- **Grain:** one row per season and team. **Key:** `(season, team_id)`.
- **Source:** as `season_sources` names, in `source`.
- **Columns:** `season`, `team_id`, `league`, `division`, `source`, `games`, `wins`, `losses`, `runs`, `at_bats`, `hits`, `doubles`, `triples`, `home_runs`, `walks`, `strikeouts`, `stolen_bases`, `caught_stealing`, `hit_by_pitch`, `sacrifice_flies`, `complete_games`, `saves`, `outs_pitched`, `hits_allowed`, `runs_allowed`, `pitcher_earned_runs`, `home_runs_allowed`, `walks_allowed`, `pitcher_strikeouts`, `errors`, `double_plays`.
- **Notes:** `pitcher_earned_runs` is the sum of the team's pitchers; use it for team ERA.

## Games and plays (read these for date ranges and situations)

### fct_games
- **Grain:** one row per regular-season game. **Key:** `game_id`.
- **Source:** Retrosheet.
- **Columns:** `season`, `game_id`, `game_date`, `game_number` (0 for a single game, 1 or 2 in a doubleheader), `game_type` (`regular`, or `playoff` for a tiebreaker game), `home_team_id`, `away_team_id`, `home_score`, `away_score`, `winning_team_id`, `losing_team_id`, `winning_pitcher_id`, `losing_pitcher_id`, `save_pitcher_id` (null when there was no save), `ballpark_id`, `day_or_night` (`day` or `night`), `start_time`, `duration_minutes`, `scheduled_innings`, `attendance`, `used_designated_hitter`, `temperature_f`, `completed_date`, `has_box_score`, `has_play_by_play`.
- **Notes:** a suspended game counts on `game_date`, the day it started; `completed_date` is filled in only for those. Order games by `game_date`, then `game_number`. Never the postseason.

### fct_team_game
- **Grain:** one row per team per game, so two per game. **Key:** `(game_id, team_id)`.
- **Source:** Retrosheet.
- **Columns:** `season`, `game_id`, `team_id`, `opponent_team_id`, `game_date`, `is_home`, `manager_id`, `wins`, `losses`, `ties`, then batting: `plate_appearances`, `at_bats`, `runs`, `hits`, `doubles`, `triples`, `home_runs`, `runs_batted_in`, `stolen_bases`, `caught_stealing`, `walks`, `intentional_walks`, `strikeouts`, `hit_by_pitch`, `sacrifice_hits`, `sacrifice_flies`, `grounded_into_double_plays`, `reached_on_interference`, `reached_with_no_out_made`, `left_on_base`; pitching: `outs_pitched`, `batters_faced`, `hits_allowed`, `doubles_allowed`, `triples_allowed`, `runs_allowed`, `team_earned_runs`, `home_runs_allowed`, `walks_allowed`, `intentional_walks_allowed`, `pitcher_strikeouts`, `hit_batters`, `wild_pitches`, `balks`, `sacrifice_hits_allowed`, `sacrifice_flies_allowed`, `stolen_bases_allowed`, `runners_caught_stealing`; fielding: `putouts`, `assists`, `errors`, `double_plays`, `triple_plays`, `passed_balls`.
- **Notes:** `wins`, `losses` and `ties` are 1 or 0; sum them for a record over any dates. `team_earned_runs` can be lower than the pitchers' sum, so for a team ERA over dates sum `earned_runs` in `fct_pitching_game`. `reached_with_no_out_made` is broader than errors; for errors only, use `fct_plays.batter_reached_on_error`.

### fct_batting_game
- **Grain:** one row per player per team per game. **Key:** `(game_id, team_id, player_id)`.
- **Source:** Retrosheet.
- **Columns:** `season`, `game_id`, `team_id`, `player_id`, `opponent_team_id`, `game_date`, `is_home`, `lineup_position`, `played_designated_hitter`, `pinch_hit`, `pinch_ran`, `plate_appearances`, `at_bats`, `runs`, `hits`, `doubles`, `triples`, `home_runs`, `runs_batted_in`, `stolen_bases`, `caught_stealing`, `walks`, `intentional_walks`, `strikeouts`, `hit_by_pitch`, `sacrifice_hits`, `sacrifice_flies`, `grounded_into_double_plays`, `reached_on_interference`, `reached_with_no_out_made`.
- **Notes:** count games with `count(distinct game_id)`. Includes players with no plate appearance, mostly pitchers. `played_designated_hitter`, `pinch_hit` and `pinch_ran` are 1 or 0.

### fct_pitching_game
- **Grain:** one row per pitcher per team per game. **Key:** `(game_id, team_id, player_id)`.
- **Source:** Retrosheet.
- **Columns:** `season`, `game_id`, `team_id`, `player_id`, `opponent_team_id`, `game_date`, `is_home`, `pitching_order`, `games_started`, `games_finished`, `complete_games`, `wins`, `losses`, `saves`, `outs_pitched`, `batters_faced`, `hits_allowed`, `doubles_allowed`, `triples_allowed`, `runs_allowed`, `earned_runs`, `home_runs_allowed`, `walks_allowed`, `intentional_walks_allowed`, `pitcher_strikeouts`, `hit_batters`, `wild_pitches`, `balks`, `sacrifice_hits_allowed`, `sacrifice_flies_allowed`, `stolen_bases_allowed`, `runners_caught_stealing`.
- **Notes:** `games_started`, `games_finished`, `complete_games`, `wins`, `losses` and `saves` are 1 or 0. `pitching_order` 1 is the starter.

### fct_plays
- **Grain:** one row per play. **Key:** `(game_id, play_number)`.
- **Source:** Retrosheet.
- **Columns:** `season`, `game_id`, `play_number`, `game_date`, `inning`, `is_bottom`, `batting_team_id`, `fielding_team_id`, `batter_id`, `pitcher_id`, `batter_side`, `pitcher_hand`, `lineup_position`, `batting_team_score_before`, `fielding_team_score_before`, `outs_before`, `outs_after`, `bases_before`, `bases_after`, `has_runner_in_scoring_position`, `runner_on_first_id`, `runner_on_second_id`, `runner_on_third_id`, `balls`, `strikes`, `pitch_sequence`, `play_text`, `batted_ball_type` (`ground_ball`, `line_drive`, `fly_ball`, `popup` or null), `is_bunt`, `runs`, `runs_batted_in`, `plate_appearances`, `at_bats`, `hits`, `singles`, `doubles`, `triples`, `home_runs`, `walks`, `intentional_walks`, `strikeouts`, `hit_by_pitch`, `sacrifice_hits`, `sacrifice_flies`, `grounded_into_double_plays`, `reached_on_interference`, `batter_reached_on_error`.
- **Notes:**
  - Some plays aren't plate appearances (steals, wild pitches): count with `sum(plate_appearances)`, never `count(*)`.
  - The counting columns describe what `batter_id` did, so sums give AVG, OBP and SLG for any split, by batter or against a pitcher.
  - `runs` are everyone who scored on the play, not runs by the batter, and not the runs charged to the pitcher, who may have inherited runners. For those, use the game tables.
  - `bases_before` and `bases_after` show occupied bases: `___` is empty, `1_3` is first and third, `123` is loaded. `bases_after` is `___` once the half-inning is over.
  - `play_number` has gaps. Switch hitters' `batter_side` is assumed opposite the pitcher's hand; `fct_pitches` has the actual side.

### fct_pitches
- **Grain:** one row per pitch. **Key:** `(game_id, at_bat_number, pitch_number)`.
- **Source:** Baseball Savant (call it Statcast), with teams and `is_bunt` from Retrosheet.
- **Columns:**
  - Situation: `season`, `game_id`, `at_bat_number`, `pitch_number`, `game_date`, `inning`, `is_bottom`, `batting_team_id`, `fielding_team_id`, `batter_id`, `pitcher_id`, `batter_side`, `pitcher_hand`, `outs_before`, `balls_before`, `strikes_before`, `bases_before`.
  - Pitch: `pitch_type` (code, such as `FF`), `pitch_name` (such as `4-Seam Fastball`, `Sweeper`), `pitch_speed` (mph), `spin_rate` (rpm), `extension_feet`, `horizontal_movement_feet`, `vertical_movement_feet`, `plate_x_feet`, `plate_z_feet`, `strike_zone_area` (1 to 14), `strike_zone_top_feet`, `strike_zone_bottom_feet`.
  - Result: `pitch_result` (`strike`, `ball` or `in_play`), `pitch_description`, `plate_appearance_result` (such as `strikeout`, `walk`, `single`, `home_run`, `field_out`), `play_number`.
  - Contact: `exit_velocity`, `launch_angle`, `is_hard_hit`, `contact_quality` (`barrel`, `solid_contact`, `flare_or_burner`, `under`, `topped`, `weak`), `batted_ball_type`, `is_bunt`, `hit_distance_feet`, `hit_coordinate_x`, `hit_coordinate_y`.
  - Expected and actual value: `expected_batting_average`, `expected_slugging`, `expected_woba_value`, `woba_value`, `woba_denominator`, `expected_woba_denominator`, `run_expectancy_change`.
  - Swing: `bat_speed`, `swing_length_feet`.
- **Notes:**
  - Balls in play are `pitch_result = 'in_play'`. Contact columns are filled in only for them, because Savant also measures fouls, and are null for the few that weren't tracked.
  - xwOBA, average exit velocity and hard-hit rate have exact formulas in `metrics.md`; use them, so answers match Savant's leaderboards. Never average `expected_woba_value`.
  - `plate_appearance_result` and `play_number` are filled in only on a plate appearance's last pitch. Leave out `truncated_pa` when counting plate appearances.
  - For official results (home runs, hits, strikeouts) use the batting tables; here they are only a check.
  - `plate_x_feet` and `horizontal_movement_feet` are from the catcher's view. `run_expectancy_change` is from the batting team's side: positive is good for the batter.

## WAR (FanGraphs, season only)

### fct_advanced_batting_season
- **Grain:** one row per season and player, all teams combined. **Key:** `(season, player_id)`.
- **Source:** FanGraphs.
- **Columns:** `season`, `player_id`, `fwar`.
- **Notes:** no counts and no teams: for plate appearances, sum `fct_batting_season_totals` by player first. A two-way player's total WAR adds `fwar` from the pitching table. Can't be split by date.

### fct_advanced_pitching_season
- **Grain:** one row per season and player, all teams combined. **Key:** `(season, player_id)`.
- **Source:** FanGraphs.
- **Columns:** `season`, `player_id`, `fwar`.
- **Notes:** only for adding to a two-way player's batting `fwar`, or ranking pitchers with batters. For a pitcher's own WAR, sum `pitcher_war` in `fct_pitcher_war_game`. Can't be split by date.

## Inputs for calculated stats

### season_constants
- **Grain:** one row per season. **Key:** `season`.
- **Source:** FanGraphs.
- **Columns:** `season`, `league_woba`, `woba_scale`, `runs_per_plate_appearance`, `fip_constant`, `walk_weight` (unintentional walks only), `hit_by_pitch_weight`, `single_weight`, `double_weight`, `triple_weight`, `home_run_weight`, `runs_per_win`, `stolen_base_runs`, `caught_stealing_runs` (negative).
- **Notes:** a season's constants apply to every date range and split in it; never recalculate them for a split.

### park_factors
- **Grain:** one row per season and team. **Key:** `(season, team_id)`.
- **Source:** FanGraphs.
- **Columns:** `season`, `team_id`, `park_factor` (a ratio: 1 is neutral, 1.12 raises runs by 12%), `fip_park_factor` (the same for FIP; used only in pitcher WAR).
- **Notes:** a five-year factor, already halved because a team plays half its games at home. It suits all of a player's games, never his home games alone or his road games alone.

### league_baselines
- **Grain:** one row per season and league. **Key:** `(season, league)`.
- **Source:** Retrosheet plays, with FanGraphs' constants.
- **Columns:** `season`, `league` (`AL` or `NL`), `wrc_per_plate_appearance`.
- **Notes:** the average hitting that wRC+ compares a batter with, over the whole season and with no park adjustment.

### win_expectancy
- **Grain:** one row per season, home team, inning, half, score, outs and bases. **Key:** `(season, home_team_id, inning, is_bottom, home_score_difference, outs, bases)`.
- **Source:** Retrosheet plays, with FanGraphs' park factors.
- **Columns:** `season`, `home_team_id`, `inning` (1 to 10; 10 is any extra inning), `is_bottom`, `home_score_difference` (home minus visitors, -10 to 10), `outs`, `bases` (written as `fct_plays.bases_before`), `home_win_expectancy` (0 to 1).
- **Notes:** assumes two equal teams, so it is not a prediction for a real game. Look up a lead over 10 as 10 and any inning after the ninth as 10. For the visitors' chance, subtract from 1.

### fct_play_wpa
- **Grain:** one row per play in `fct_plays`. **Key:** `(game_id, play_number)`.
- **Source:** Retrosheet plays, with FanGraphs' park factors.
- **Columns:** `season`, `game_id`, `play_number`, `game_date`, `batting_team_id`, `fielding_team_id`, `credited_player_id`, `pitcher_id`, `home_win_expectancy_before`, `home_win_expectancy_after`, `win_probability_added` (from the batting team's side).
- **Notes:** for batters and runners, sum `win_probability_added` by `credited_player_id`, never by `fct_plays.batter_id`, which would give a batter his teammates' steals. For pitchers, sum by `pitcher_id` and reverse the sign.

## Saber's own WAR
**Pitchers: use `pitcher_war`. Batters: don't answer from `fct_batter_war_game` yet.** The dashboard still shows `fwar` for batters, so use that until it switches.

### fct_pitcher_war_game
- **Grain:** one row per pitcher per game. **Key:** `(game_id, team_id, player_id)`.
- **Source:** Retrosheet and Savant, with FanGraphs' park factors.
- **Columns:** `season`, `game_id`, `game_date`, `team_id`, `player_id`, `is_start`, `outs_pitched`, `infield_flies`, `framing_runs` (runs his catchers saved him), `leverage_index` (when he entered; null for a start), `pitcher_war`.
- **Notes:** sum `pitcher_war` over any games, dates, teams or leagues; show one place. Based on FIP, not runs allowed. A date range keeps the season's leverage and runs per win.

### fct_batter_war_game
- **Grain:** one row per player per game, as in `fct_batting_game`. **Key:** `(game_id, team_id, player_id)`.
- **Source:** Retrosheet and Savant, with FanGraphs' constants and park factors.
- **Columns:** `season`, `game_id`, `game_date`, `team_id`, `player_id`, `plate_appearances`, `batting_runs`, `steal_runs`, `advance_runs` (extra bases taken), `position_runs`, `fielding_runs`, `framing_runs` (catchers), `league_runs`, `replacement_runs`, `batter_war` (the eight added up and divided by `runs_per_win`).
- **Notes:** sum over any games. Over a date range `advance_runs` is an estimate, because Savant gives it only by season.

### fct_fielding_runs_game
- **Grain:** one row per player and position per game. **Key:** `(game_id, team_id, player_id, position)`.
- **Source:** Savant for the runs, Retrosheet for the innings.
- **Columns:** `season`, `game_id`, `game_date`, `team_id`, `player_id`, `position` (2 catcher to 9 right field; no pitchers), `outs_played`, `range_runs`, `arm_runs`, `throwing_runs` and `blocking_runs` (catchers), `fielding_runs` (the four added up, less the average at the position).
- **Notes:** add `fielding_runs` up over any games. Framing is not in it. One game says little about a fielder.

### fct_framing_game
- **Grain:** one row per game, catcher and pitcher. **Key:** `(game_id, catcher_id, pitcher_id)`.
- **Source:** Savant pitches, with the catcher from Retrosheet.
- **Columns:** `season`, `game_id`, `catcher_id`, `pitcher_id`, `called_pitches`, `extra_strikes` (above the number expected), `framing_runs`.
- **Notes:** our own estimate. `framing_runs` uses the catcher's season average, so one game's value doesn't describe that game.

### fct_runner_advances
- **Grain:** one row per play and runner. **Key:** `(game_id, play_number, runner_id)`.
- **Source:** Retrosheet plays, with hit distance from Savant.
- **Columns:** `season`, `game_id`, `play_number`, `game_date`, `team_id`, `runner_id`, `play_type` (`single`, `double` or `fly_out`), `start_base` (1 to 3), `result` (`first`, `second`, `third`, `scored` or `out`), `advance_runs`.
- **Notes:** no steals, and no runner whose result Retrosheet doesn't show.

### leverage_index
- **Grain:** one row per season, inning, half, score, outs and bases. **Key:** `(season, inning, is_bottom, home_score_difference, outs, bases)`.
- **Source:** Retrosheet plays, with `win_expectancy`.
- **Columns:** `season`, `inning`, `is_bottom`, `home_score_difference`, `outs`, `bases`, `leverage_index` (1 is average, 2 matters twice as much).
- **Notes:** look situations up as in `win_expectancy`. A game the home team has already won has no row.

## Lahman season detail
Lahman's own season tables. For season totals prefer the `*_season_totals` tables above; use these for the stats only they have.

### fct_batting_season
- **Grain:** one row per player per stint. **Key:** `(season, player_id, stint)`.
- **Source:** Lahman.
- **Columns:** `season`, `player_id`, `stint`, `team_id`, `league`, `games`, `plate_appearances`, `at_bats`, `runs`, `hits`, `doubles`, `triples`, `home_runs`, `runs_batted_in`, `stolen_bases`, `caught_stealing`, `walks`, `intentional_walks`, `strikeouts`, `hit_by_pitch`, `sacrifice_hits`, `sacrifice_flies`, `grounded_into_double_plays`.

### fct_pitching_season
- **Grain:** one row per player per stint. **Key:** `(season, player_id, stint)`.
- **Source:** Lahman.
- **Columns:** `season`, `player_id`, `stint`, `team_id`, `league`, `games`, `games_started`, `games_finished`, `complete_games`, `shutouts`, `wins`, `losses`, `saves`, `outs_pitched`, `batters_faced`, `hits_allowed`, `runs_allowed`, `earned_runs`, `home_runs_allowed`, `walks_allowed`, `intentional_walks_allowed`, `pitcher_strikeouts`, `hit_batters`, `wild_pitches`, `balks`, `sacrifice_hits_allowed`, `sacrifice_flies_allowed`, `double_plays_induced`.
- **Notes:** the only home of `shutouts` and `double_plays_induced`.

### fct_fielding_season
- **Grain:** one row per player per stint per position. **Key:** `(season, player_id, stint, position)`.
- **Source:** Lahman.
- **Columns:** `season`, `player_id`, `stint`, `position`, `team_id`, `league`, `games`, `games_started`, `outs_played`, `putouts`, `assists`, `errors`, `double_plays`, `passed_balls`, `wild_pitches`, `stolen_bases_allowed`, `runners_caught_stealing`.
- **Notes:** left, center and right field are combined as `OF`. Don't add games across positions: a player can play several in one game. The catcher columns are filled in only for catchers.

### fct_team_season
- **Grain:** one row per team per season. **Key:** `(season, team_id)`.
- **Source:** Lahman.
- **Columns:** `season`, `team_id`, `home_attendance`, `division_rank`, `won_division`, `won_wild_card`, `won_league`, `won_world_series`, `games`, `home_games`, `wins`, `losses`, `runs`, `at_bats`, `hits`, `doubles`, `triples`, `home_runs`, `walks`, `strikeouts`, `stolen_bases`, `caught_stealing`, `hit_by_pitch`, `sacrifice_flies`, `complete_games`, `shutouts`, `saves`, `outs_pitched`, `hits_allowed`, `runs_allowed`, `pitcher_earned_runs`, `home_runs_allowed`, `walks_allowed`, `pitcher_strikeouts`, `errors`, `double_plays`.
- **Notes:** the only home of postseason results (`won_league`, `won_world_series`) and final division rank. Postseason games themselves are not loaded.

## Coverage

### season_sources
- **Grain:** one row per season. **Key:** `season`.
- **Columns:** `season`, `lahman_complete`, `season_totals_source` (`lahman` or `retrosheet`), `lahman_teams`, `retrosheet_teams`, `lahman_team_games`, `retrosheet_team_games`.
- **Notes:** says which source answers each season's totals; name it in the answer.

### source_coverage
- **Grain:** one row per season and source. **Key:** `(season, source)`.
- **Columns:** `season`, `source` (`lahman`, `retrosheet`, `savant` or `fangraphs`), `stat_lines`, `players`, `unmatched_players`, `games`, `games_without_box_score`, `games_without_play_by_play`, `unmatched_games`.
- **Notes:** a season and source with no row is not loaded. Check it when a question might fall in a gap, and mention any gap that affects the answer.
