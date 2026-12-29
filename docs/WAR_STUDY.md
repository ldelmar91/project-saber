# WAR study

_Research for design doc §12.17, done Dec 28, 2026, on the 2025 season. Nothing was built. **Decided the same day:** Saber calculates pitching, batting and total WAR. FanGraphs' WAR becomes a check that only tests read, and Saber never shows it._

_The first round, below, concluded that fielding could not be calculated. The second round solved it with Savant's fielding values; its results replace the batter figures in the first round._

## Summary
We can calculate pitcher WAR almost exactly as FanGraphs does, from data we already have, for any dates. For batters, everything but fielding can be calculated to within about 0.1 wins. Fielding can't: our own version misses by more than it is worth.

| | Average miss | 95% are within | Worst miss |
|---|---:|---:|---:|
| Pitchers, all our own data (542 with 20+ IP) | 0.024 | 0.07 | 0.20 |
| Batters, all our own except fielding (461 with 100+ PA) | 0.08 | 0.23 | 0.61 |
| Batters, all our own including fielding | 0.35 | 1.01 | 2.31 |

All misses are in wins, against FanGraphs' published WAR.

**Recommendation: build it in two steps.** Pitchers first. Then batters, with fielding imported from Baseball Savant's Fielding Run Value, but only after a small download proves that it matches and works by date. Until then, batters keep FanGraphs' WAR.

## Pitchers
FanGraphs starts from FIP, not runs allowed. Fed with FanGraphs' own infield flies and framing and our leverage, the formula comes within 0.05 wins of every pitcher. The first test missed by up to 0.44. These parts explain gaps of that size:

| Part | What it does | Our source | Average / worst miss without it |
|---|---|---|---:|
| FIP park factor | FanGraphs uses a separate park factor for FIP, not the run factor used in wRC+ | FanGraphs; already downloaded, not loaded | 0.068 / 0.64 (run factor instead) |
| Infield flies | Count like strikeouts | Savant popups landing within 130 feet of the plate | 0.073 / 0.41 |
| Catcher framing | Takes away the help a pitcher got from his catcher's framing | Our model of called pitches from Savant | 0.044 / 0.43 |
| Leverage | Gives relievers more credit for close games | Our win-expectancy table; correlates 0.998 with FanGraphs' | not tested |

- With all four, the average miss is 0.024 to 0.027, depending on whether popups count to 130 or 140 feet.
- Retrosheet marks popups too, but with too little detail about distance: using it for infield flies raises the average miss to 0.037. Retrosheet alone, with no framing either, gives 0.053 and 0.45 at worst.
- Starts and relief appearances are calculated separately, then added.

## Batters

| Part | Our source | Average miss, in runs | Verdict |
|---|---|---:|---|
| Batting | Retrosheet | 0.02 | Matches |
| Stolen bases | Retrosheet | 0.00 | Matches |
| Replacement level | Retrosheet | 0.00 | Matches |
| Position | Retrosheet innings | 0.14 | Matches; the DH value was fitted to FanGraphs |
| League adjustment | Calculated, AL and NL apart | – | Included in the totals |
| Other baserunning | Retrosheet runner advances | 0.84 | Fair; correlation 0.74 |
| Catcher framing | Savant called pitches | – | Good; correlation 0.94 |
| Catcher throwing and blocking | Retrosheet | 1.56 | Fair; correlation 0.83 |
| Fielding range, other positions | Savant batted balls | 3.46 | Not usable; correlation 0.62 |

About 10 runs make a win. With FanGraphs' fielding and baserunning, the rest comes within 0.019 wins on average.

**Why fielding fails.** FanGraphs uses Statcast's fielding values, which know where each fielder stood and how far he had to run. The pitch files give only where the ball went. Our estimate misses by 3.46 runs on average, no better than giving every fielder zero.

**A way around it.** Savant publishes Fielding Run Value, the numbers FanGraphs switched to in 2022 and 2024. Its page has start and end dates back to 2018, grouping by month and position, and a CSV link, and Savant's `robots.txt` allows scripts. No file was downloaded, so whether it matches FanGraphs and works for short ranges is unproven. Savant's baserunning page seems to offer only whole seasons, so our own version would still cover date ranges.

## Second round: batter WAR with Savant's fielding
Small files for 2025 were downloaded from Savant to test the way around. Batters with 100+ PA (461), misses in wins against FanGraphs' WAR:

| Version | Average miss | 95% are within | Worst miss |
|---|---:|---:|---:|
| Savant fielding and baserunning, our framing | 0.049 | 0.17 | 0.56 |
| The same with Savant's framing | 0.047 | 0.15 | 0.59 |
| The same with FanGraphs' framing | 0.034 | 0.10 | 0.31 |

- **Fielding.** FanGraphs takes Savant's range and arm runs (throwing and blocking for catchers), then subtracts each position's league average per inning. Without that step the average miss for non-catchers is 1.0 runs; with it, 0.19. Savant's double-play and first-base receiving runs are not used.
- **Baserunning.** Savant's `runner_runs_XB` is FanGraphs' XBR: no player differs by more than 0.24 runs. Savant offers it by season only.
- **Framing** causes the largest misses left, all of them catchers. FanGraphs uses its own model. Ours and Savant's match it about equally well (correlations 0.94 and 0.95). Both do best scaled down, ours to 0.8 and Savant's to 0.85, values chosen on this same season.
- **Dates.** Fielding can be downloaded for any range, even one day, and by position. The months of 2025 add up exactly to the season.
- **Not tested:** any other season; adding up single days; batter WAR over a date range against FanGraphs'. Savant's date filters start in 2018, so 2015 to 2017 need another answer before history is loaded.

A prototype of pitcher WAR stored per game, with leverage and framing in SQL, kept the 0.024 average and 0.20 worst miss, and makes any dates add up exactly.

## Date ranges
- Every pitcher input has a date. Two half-seasons add up to the season within 0.02 wins on average and 0.19 at worst. Six months add up less well: 0.06 on average, 0.36 at worst, and 0.04 too high. Relievers' leverage is averaged over each range, which is one likely cause.
- FanGraphs' WAR for date ranges was not compared, because we have no copy of it.
- Batting, steals, position and replacement level add up by design. Fielding depends on the Savant download.

## Limits
- One season. The popup distance, the 0.73 scaling on baserunning and the DH value were chosen on the same 2025 data they are judged on. The popup distance scored the same on two random halves of the pitchers.
- FanGraphs' overview pages are partly out of date, so some steps were confirmed by fitting its 2025 numbers, not by reading them.
- "All our own" still uses FanGraphs' yearly constants and park factors, as wRC+ does.

## First plan, replaced by the decision above
1. **Pitcher WAR.** Load the FIP park factor. Add tables for leverage, infield flies and framing. The framing model is the largest piece: it needs a strike chance for every called pitch, in SQL.
2. **Fielding test.** Download one season and one month of Fielding Run Value and compare them with FanGraphs.
3. **Batter WAR,** if step 2 passes.

It would change the brief (a non-goal is "calculating WAR ourselves"), hard rule 1, design doc §4 and the glossary. Our number should get its own name, because `fwar` means FanGraphs' value.

## Sources
- [Calculating pitcher WAR, a complete example](https://library.fangraphs.com/calculating-pitcher-war-a-complete-example), [WAR for pitchers](https://library.fangraphs.com/war/calculating-war-pitchers) and [WAR for position players](https://library.fangraphs.com/war/war-position-players/) (FanGraphs)
- [WAR update: catcher framing](https://blogs.fangraphs.com/war-update-catcher-framing/) (2019), [WAR fielding update](https://blogs.fangraphs.com/a-fangraphs-war-fielding-update/) (2022) and [2024 WAR update](https://blogs.fangraphs.com/2024-fangraphs-war-update/) (FanGraphs)
- [Fielding Run Value leaderboard](https://baseballsavant.mlb.com/leaderboard/fielding-run-value) (Baseball Savant)
