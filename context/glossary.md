# Glossary

What every stat and term means, in plain words: the one place these definitions live. The dashboard's tooltips and Glossary tab and the agent both read this file, and nothing else repeats it. `metrics.md` stays the authority on formulas and who qualifies; each entry here points to it rather than copying it. Changes need human approval (CLAUDE.md).

Status: **approved** (Dec 27, 2026; the calculated advanced stats Dec 28, 2026).

## How entries are written
Each stat is a `###` heading (the label the dashboard shows) followed by the same fields, so code and tests can read the file:

- **Key**: the column name the metrics return, such as `wrc_plus`. Several keys can share an entry.
- **Name**: the full name.
- **Means**: one or two plain sentences.
- **Good**: a rough benchmark for a full season, where one is standard. These are rules of thumb, not computed from our data.
- **Better**: `higher` or `lower`. Statcast stats are higher for batters and lower for pitchers, who allowed them.
- **Source**: who publishes it in this project (design doc §4).
- **Also called**: other words a fan might use, so the agent can match them.
- **Formula**: a link to its section in `metrics.md`.

An entry with **Used by: agent** is for the agent only; the dashboard doesn't show it.

## Batting: Standard

### G
- **Key:** `games`
- **Name:** Games
- **Means:** Games the player appeared in.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** games played, GP
- **Formula:** [Season lines](metrics.md#season-lines)

### PA
- **Key:** `plate_appearances`
- **Name:** Plate appearances
- **Means:** Every trip to the plate, however it ended. It's the sample size behind a batter's rate stats.
- **Good:** 502 qualifies for a full season.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** trips to the plate
- **Formula:** [Season lines](metrics.md#season-lines)

### AB
- **Key:** `at_bats`
- **Name:** At-bats
- **Means:** Plate appearances minus walks, hit-by-pitches, sacrifices and catcher's interference. AVG and SLG divide by it.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** at bats
- **Formula:** [Season lines](metrics.md#season-lines)

### R
- **Key:** `runs`
- **Name:** Runs scored
- **Means:** Times the player crossed home plate.
- **Good:** 100 is a big season.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** runs
- **Formula:** [Season lines](metrics.md#season-lines)

### H
- **Key:** `hits`
- **Name:** Hits
- **Means:** Times the batter reached base on a hit: singles, doubles, triples and home runs.
- **Good:** 200 is a rare, excellent season.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** base hits
- **Formula:** [Season lines](metrics.md#season-lines)

### 2B
- **Key:** `doubles`
- **Name:** Doubles
- **Means:** Hits on which the batter reached second base.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** two-baggers
- **Formula:** [Season lines](metrics.md#season-lines)

### 3B
- **Key:** `triples`
- **Name:** Triples
- **Means:** Hits on which the batter reached third base. Rare, and usually a sign of speed.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** three-baggers
- **Formula:** [Season lines](metrics.md#season-lines)

### HR
- **Key:** `home_runs`
- **Name:** Home runs
- **Means:** Hits on which the batter rounded all the bases, usually by hitting the ball over the fence.
- **Good:** 30 is a big season; 50 is historic.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** homers, dingers, long balls
- **Formula:** [Batting formulas](metrics.md#batting-formulas)

### RBI
- **Key:** `runs_batted_in`
- **Name:** Runs batted in
- **Means:** Runners, the batter included, who scored because of the batter's plate appearance. It depends heavily on teammates getting on base first.
- **Good:** 100 is a big season.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** ribbies
- **Formula:** [Batting formulas](metrics.md#batting-formulas)

### SB
- **Key:** `stolen_bases`
- **Name:** Stolen bases
- **Means:** Bases the runner took without a hit, walk or error, usually while the pitcher threw.
- **Good:** 30 is a lot.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** steals, swipes
- **Formula:** [Batting formulas](metrics.md#batting-formulas)

### CS
- **Key:** `caught_stealing`
- **Name:** Caught stealing
- **Means:** Times the runner was thrown out trying to steal.
- **Better:** lower
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Formula:** [Season lines](metrics.md#season-lines)

### BB
- **Key:** `walks`
- **Name:** Walks
- **Means:** Times the batter reached first on four balls, intentional walks included.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** bases on balls, free passes
- **Formula:** [Season lines](metrics.md#season-lines)

### SO
- **Key:** `strikeouts`
- **Name:** Strikeouts
- **Means:** Times the batter struck out.
- **Better:** lower
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** K, Ks, punchouts
- **Formula:** [Season lines](metrics.md#season-lines)

### AVG
- **Key:** `batting_average`
- **Name:** Batting average
- **Means:** Hits per at-bat.
- **Good:** About .245 is average; .300 is excellent.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** batting avg, BA
- **Formula:** [Batting formulas](metrics.md#batting-formulas)

### OBP
- **Key:** `on_base_percentage`
- **Name:** On-base percentage
- **Means:** How often the batter reached base by a hit, walk or hit-by-pitch.
- **Good:** About .315 is average; .370 is excellent.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** on-base
- **Formula:** [Batting formulas](metrics.md#batting-formulas)

### SLG
- **Key:** `slugging_percentage`
- **Name:** Slugging percentage
- **Means:** Total bases per at-bat, so extra-base hits count more. It measures power.
- **Good:** About .400 is average; .500 is excellent.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** slugging
- **Formula:** [Batting formulas](metrics.md#batting-formulas)

### OPS
- **Key:** `on_base_plus_slugging`
- **Name:** On-base plus slugging
- **Means:** OBP plus SLG: a quick all-round measure of a hitter.
- **Good:** About .715 is average; .900 is excellent.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Formula:** [Batting formulas](metrics.md#batting-formulas)

## Pitching: Standard

### W
- **Key:** `wins`
- **Name:** Wins
- **Means:** Games the pitcher was credited with winning. It depends heavily on his team's hitting. In standings, a team's wins.
- **Good:** 15 is a strong season for a starter.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates and standings
- **Also called:** victories
- **Formula:** [Pitching formulas](metrics.md#pitching-formulas)

### L
- **Key:** `losses`
- **Name:** Losses
- **Means:** Games the pitcher was charged with losing. In standings, a team's losses.
- **Better:** lower
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates and standings
- **Formula:** [Pitching formulas](metrics.md#pitching-formulas)

### GS
- **Key:** `games_started`
- **Name:** Games started
- **Means:** Games the pitcher started.
- **Good:** About 30 is a full season for a starter.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** starts
- **Formula:** [Season lines](metrics.md#season-lines)

### SV
- **Key:** `saves`
- **Name:** Saves
- **Means:** Close wins the pitcher finished while protecting the lead.
- **Good:** 30 is a strong season for a closer.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Formula:** [Pitching formulas](metrics.md#pitching-formulas)

### IP
- **Key:** `innings_pitched`
- **Name:** Innings pitched
- **Means:** Outs recorded, divided by three. ".1" means one extra out and ".2" two, so 162.1 is 162 and a third innings.
- **Good:** 162 qualifies for a full season; 180 is a workhorse.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** innings
- **Formula:** [Pitching formulas](metrics.md#pitching-formulas)

### H (allowed)
- **Key:** `hits_allowed`
- **Name:** Hits allowed
- **Means:** Hits batters got against the pitcher.
- **Better:** lower
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Formula:** [Season lines](metrics.md#season-lines)

### R (allowed)
- **Key:** `runs_allowed`
- **Name:** Runs allowed
- **Means:** Runs scored against the pitcher, earned or not. In standings, every run the team allowed (RA).
- **Better:** lower
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates and standings
- **Also called:** RA
- **Formula:** [Season lines](metrics.md#season-lines)

### ER
- **Key:** `earned_runs`
- **Name:** Earned runs
- **Means:** Runs the pitcher allowed that didn't come from errors or passed balls. ERA counts only these.
- **Better:** lower
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Formula:** [Pitching formulas](metrics.md#pitching-formulas)

### HR (allowed)
- **Key:** `home_runs_allowed`
- **Name:** Home runs allowed
- **Means:** Home runs hit against the pitcher.
- **Better:** lower
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** homers allowed
- **Formula:** [Season lines](metrics.md#season-lines)

### BB (allowed)
- **Key:** `walks_allowed`
- **Name:** Walks allowed
- **Means:** Walks the pitcher issued, intentional walks included.
- **Better:** lower
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Formula:** [Season lines](metrics.md#season-lines)

### SO (pitching)
- **Key:** `pitcher_strikeouts`
- **Name:** Strikeouts
- **Means:** Batters the pitcher struck out.
- **Good:** 200 is a big season for a starter.
- **Better:** higher
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Also called:** K, Ks, punchouts
- **Formula:** [Pitching formulas](metrics.md#pitching-formulas)

### ERA
- **Key:** `earned_run_average`
- **Name:** Earned run average
- **Means:** Earned runs the pitcher allowed per nine innings.
- **Good:** About 4.10 is average; under 3.00 is excellent.
- **Better:** lower
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Formula:** [Pitching formulas](metrics.md#pitching-formulas)

### WHIP
- **Key:** `whip`
- **Name:** Walks plus hits per inning pitched
- **Means:** How many batters reached base by a walk or hit, per inning.
- **Good:** About 1.28 is average; under 1.10 is excellent.
- **Better:** lower
- **Source:** Lahman for seasons (Retrosheet when Lahman doesn't cover one); Retrosheet for dates
- **Formula:** [Pitching formulas](metrics.md#pitching-formulas)

## Advanced

### WAR
- **Key:** `war`, `batter_war`, `pitcher_war`
- **Name:** Wins above replacement
- **Means:** How many wins a player added over a freely available replacement player. Batting WAR counts hitting, running, fielding and how hard the position is. Pitching WAR credits what a pitcher controls most (strikeouts, walks, homers and infield popups), not the runs he allowed. Both adjust for the park. Total WAR adds the two, which matters most for a two-way player.
- **Good:** 2 is a solid regular; 5 is an All-Star; 8 is an MVP season. Over a month, 1 is excellent.
- **Better:** higher
- **Source:** Calculated from Retrosheet and Statcast, with FanGraphs' constants and park factors
- **Also called:** wins above replacement, total WAR, batting WAR, pitching WAR
- **Formula:** [WAR](metrics.md#war)

### wOBA
- **Key:** `woba`
- **Name:** Weighted on-base average
- **Means:** An on-base average that gives each way of reaching base its true run value, so a home run counts for more than a walk. On the same scale as OBP.
- **Good:** About .315 is average; .370 is excellent.
- **Better:** higher
- **Source:** Calculated from Retrosheet, with FanGraphs' yearly weights
- **Formula:** [Calculated advanced stats](metrics.md#calculated-advanced-stats)

### wRC+
- **Key:** `wrc_plus`
- **Name:** Weighted runs created plus
- **Means:** Runs a batter created, adjusted for his ballpark and league. 100 is the league average for the whole season, and each point is one percent better or worse.
- **Good:** 100 is average; 140 is excellent; under 80 is poor.
- **Better:** higher
- **Source:** Calculated from Retrosheet, with FanGraphs' yearly constants and park factors
- **Formula:** [Calculated advanced stats](metrics.md#calculated-advanced-stats)

### ISO
- **Key:** `isolated_power`
- **Name:** Isolated power
- **Means:** Extra bases per at-bat: slugging percentage minus batting average. It shows raw power, because singles don't count.
- **Good:** About .160 is average; .250 is excellent.
- **Better:** higher
- **Source:** Calculated from Retrosheet
- **Also called:** isolated slugging
- **Formula:** [Calculated advanced stats](metrics.md#calculated-advanced-stats)

### BABIP
- **Key:** `babip`, `pitcher_babip`
- **Name:** Batting average on balls in play
- **Means:** How often a ball put in play falls for a hit, leaving out home runs. For pitchers it's what they allowed. It swings with luck and defense, so a very high or low number often drifts back toward average.
- **Good:** About .290 is average for both; far from it over a short stretch is often luck.
- **Better:** higher for batters, lower for pitchers
- **Source:** Calculated from Retrosheet
- **Formula:** [Calculated advanced stats](metrics.md#calculated-advanced-stats)

### BB%
- **Key:** `walk_rate`, `pitcher_walk_rate`
- **Name:** Walk rate
- **Means:** The share of plate appearances that end in a walk. For pitchers it's the share of batters they walked.
- **Good:** About 8.5% is average; 12% is excellent for a batter, under 6% for a pitcher.
- **Better:** higher for batters, lower for pitchers
- **Source:** Calculated from Retrosheet
- **Also called:** walk percentage
- **Formula:** [Calculated advanced stats](metrics.md#calculated-advanced-stats)

### K%
- **Key:** `strikeout_rate`
- **Name:** Strikeout rate
- **Means:** The share of a batter's plate appearances that end in a strikeout.
- **Good:** About 22% is average; under 15% is excellent.
- **Better:** lower
- **Source:** Calculated from Retrosheet
- **Also called:** strikeout percentage, SO%
- **Formula:** [Calculated advanced stats](metrics.md#calculated-advanced-stats)

### BB/K
- **Key:** `walks_per_strikeout`
- **Name:** Walks per strikeout
- **Means:** How many walks a batter draws for each strikeout. It shows how well he controls the strike zone.
- **Good:** About 0.40 is average; 0.80 is excellent.
- **Better:** higher
- **Source:** Calculated from Retrosheet
- **Also called:** walk-to-strikeout ratio
- **Formula:** [Calculated advanced stats](metrics.md#calculated-advanced-stats)

### WPA
- **Key:** `wpa`, `pitcher_wpa`
- **Name:** Win probability added
- **Means:** How much a player's plays changed his team's chance of winning, added up. A homer in a tied ninth counts far more than one in a blowout, so it tells the story of what happened rather than how good a player is. Batters also get their own steals and other running plays; pitchers get the opposite of what the hitters gained.
- **Good:** 0 is average; 3 or more over a full season is excellent.
- **Better:** higher
- **Source:** Calculated from Retrosheet, with FanGraphs' park factors
- **Formula:** [Calculated advanced stats](metrics.md#calculated-advanced-stats)

### FIP
- **Key:** `fip`
- **Name:** Fielding independent pitching
- **Means:** An estimate of ERA from only what a pitcher controls: strikeouts, walks, hit batters and home runs. On the same scale as ERA. An ERA well below FIP suggests luck or good defense.
- **Good:** About 4.10 is average; under 3.00 is excellent.
- **Better:** lower
- **Source:** Calculated from Retrosheet, with FanGraphs' yearly constant
- **Formula:** [Calculated advanced stats](metrics.md#calculated-advanced-stats)

### K% (pitching)
- **Key:** `pitcher_strikeout_rate`
- **Name:** Strikeout rate (pitching)
- **Means:** The share of batters faced that the pitcher struck out. Fairer than strikeouts per nine innings, because a pitcher who allows many baserunners faces more batters.
- **Good:** About 22% is average; 28% is excellent.
- **Better:** higher
- **Source:** Calculated from Retrosheet
- **Also called:** strikeout percentage, SO%
- **Formula:** [Calculated advanced stats](metrics.md#calculated-advanced-stats)

## Statcast

### xwOBA
- **Key:** `xwoba`
- **Name:** Expected weighted on-base average
- **Means:** The wOBA a batter would expect from how hard and at what angle he hit the ball, and from his strikeouts and walks. It takes out defense and luck. For pitchers it's what they allowed.
- **Good:** About .315 is average; .370 is excellent for a batter.
- **Better:** higher for batters, lower for pitchers
- **Source:** Statcast, via Baseball Savant
- **Formula:** [Statcast metrics](metrics.md#statcast-metrics-from-baseball-savant)

### EV (mph)
- **Key:** `average_exit_velocity`
- **Name:** Average exit velocity
- **Means:** How fast the ball left the bat, in miles per hour, averaged over balls in play without bunts.
- **Good:** About 88.5 is average; 92 is elite for a batter.
- **Better:** higher for batters, lower for pitchers
- **Source:** Statcast, via Baseball Savant
- **Also called:** exit velo
- **Formula:** [Statcast metrics](metrics.md#statcast-metrics-from-baseball-savant)

### Hard-hit %
- **Key:** `hard_hit_rate`
- **Name:** Hard-hit rate
- **Means:** The share of balls in play hit 95 mph or harder.
- **Good:** About 40% is average; 50% is elite for a batter.
- **Better:** higher for batters, lower for pitchers
- **Source:** Statcast, via Baseball Savant
- **Formula:** [Statcast metrics](metrics.md#statcast-metrics-from-baseball-savant)

### Hard hit
- **Key:** `hard_hit_balls`
- **Name:** Hard-hit balls
- **Means:** Balls in play hit 95 mph or harder: the count behind Hard-hit %.
- **Better:** higher for batters, lower for pitchers
- **Source:** Statcast, via Baseball Savant
- **Formula:** [Statcast metrics](metrics.md#statcast-metrics-from-baseball-savant)

### Balls in play
- **Key:** `balls_in_play`
- **Name:** Balls in play
- **Means:** Batted balls put into the field of play, including home runs. The sample behind EV and Hard-hit %.
- **Source:** Statcast, via Baseball Savant
- **Also called:** BIP, batted balls
- **Formula:** [Statcast metrics](metrics.md#statcast-metrics-from-baseball-savant)

### Pitches
- **Key:** `pitches`
- **Name:** Pitches
- **Means:** Pitches the batter saw, or the pitcher threw.
- **Source:** Statcast, via Baseball Savant
- **Formula:** [Statcast metrics](metrics.md#statcast-metrics-from-baseball-savant)

## Standings

### Pct
- **Key:** `winning_percentage`
- **Name:** Winning percentage
- **Means:** The share of games won.
- **Good:** .500 is even; .600 is excellent.
- **Better:** higher
- **Source:** Retrosheet
- **Also called:** win pct
- **Formula:** [Standings](metrics.md#standings)

### GB
- **Key:** `games_behind`
- **Name:** Games behind
- **Means:** How far a team trails the leader of its group: half the gap in wins plus half the gap in losses. The leader shows "-".
- **Better:** lower
- **Source:** Retrosheet
- **Formula:** [Standings](metrics.md#standings)

### Games above .500
- **Key:** `games_above_500`
- **Name:** Wins minus losses
- **Means:** How far a team's record is from even. A 94-68 team is 26 games above .500; a losing record is negative. The gap between two teams is twice the games behind.
- **Good:** 0 is even; +20 (91-71) is a strong season.
- **Better:** higher
- **Source:** Retrosheet
- **Also called:** games over .500
- **Formula:** [Standings](metrics.md#standings)

### WCGB
- **Key:** `wild_card_games_behind`
- **Name:** Wild-card games behind
- **Means:** For a wild-card team, games ahead of the best team without one (shown +4.0). For anyone else, games behind the last wild-card team.
- **Better:** lower
- **Source:** Retrosheet
- **Formula:** [Standings](metrics.md#standings)

### Div / WC
- **Key:** `status`
- **Name:** Playoff position
- **Means:** "Div" leads its division; WC1 to WC3 hold the league's three wild-card spots. "(tied)" marks a tie no tiebreaker has settled. When division leaders tie, one wins the division and the other takes a wild card.
- **Source:** Retrosheet
- **Formula:** [Standings](metrics.md#standings)

### RS
- **Key:** `runs_scored`
- **Name:** Runs scored
- **Means:** Every run the team scored in the period.
- **Better:** higher
- **Source:** Retrosheet
- **Formula:** [Standings](metrics.md#standings)

### Diff
- **Key:** `run_differential`
- **Name:** Run differential
- **Means:** Runs scored minus runs allowed. Over a season it predicts a team's record better than its record so far does.
- **Good:** +100 is a strong season.
- **Better:** higher
- **Source:** Retrosheet
- **Also called:** run diff
- **Formula:** [Standings](metrics.md#standings)

### L10
- **Key:** `last_10`
- **Name:** Last 10 games
- **Means:** The team's record in its last ten games of the period.
- **Source:** Retrosheet
- **Formula:** [Standings](metrics.md#standings)

### Streak
- **Key:** `streak`
- **Name:** Streak
- **Means:** The team's current run of wins (W3) or losses (L2).
- **Source:** Retrosheet
- **Formula:** [Standings](metrics.md#standings)

## Terms
Words the agent needs that aren't table columns.

### Qualified
- **Used by:** agent
- **Means:** A player who batted or pitched enough for a rate-stat leaderboard: 3.1 plate appearances or 1 inning per team game (502 PA or 162 IP in a full season). Counting stats have no minimum.
- **Formula:** [Qualifying](metrics.md#qualifying)

### This season
- **Used by:** agent
- **Means:** The latest season loaded, never today's date.
- **Formula:** [General rules](metrics.md#general-rules)

### Two-way player
- **Used by:** agent
- **Means:** MLB's rule: at least 20 innings pitched and at least 20 games with 3 or more plate appearances. In 2025, only Shohei Ohtani.
- **Formula:** [Player roles](metrics.md#player-roles)

### Rate and counting stats
- **Used by:** agent
- **Means:** A counting stat adds up (HR, RBI, WAR). A rate stat divides one count by another (AVG, ERA, wOBA) and needs enough playing time to mean much, so its leaderboard lists only qualified players.
- **Formula:** [Qualifying](metrics.md#qualifying)

### Statcast and Baseball Savant
- **Used by:** agent
- **Means:** Statcast is MLB's ball-tracking system; Baseball Savant is the MLB site that publishes its data. Answers call these Statcast stats and name the source "Statcast, via Baseball Savant".
- **Formula:** [Statcast metrics](metrics.md#statcast-metrics-from-baseball-savant)

### Whiff rate
- **Used by:** agent
- **Means:** The share of swings that miss, foul tips included. For pitchers it's how often batters missed against them. It divides by swings, not by all pitches.
- **Good:** About 25% is average. Under 17% is excellent for a batter, over 31% for a pitcher.
- **Also called:** whiffs, whiff percentage, swing-and-miss rate
- **Formula:** [Statcast metrics](metrics.md#statcast-metrics-from-baseball-savant)

### Curveball
- **Used by:** agent
- **Means:** A curveball, knuckle curve or slow curve. Sweepers and slurves are separate pitches.
- **Formula:** [Pitch-level questions](metrics.md#pitch-level-questions)

### High fastball
- **Used by:** agent
- **Means:** A four-seam fastball in the top third of the batter's strike zone or above it. Sinkers and cutters aren't counted.
- **Formula:** [Pitch-level questions](metrics.md#pitch-level-questions)
