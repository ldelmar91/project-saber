# Ingest design: a season in progress (M7)

_Approved by the owner on Dec 31, 2026. M8 builds it and proves it on 2026; M12 runs it live. Until M12, its numbers stay out of the app._

## The problem
Lahman is published once a year, months after the season. Retrosheet publishes twice a year, and a finished season first appears in the late-fall release: 2026 arrived on [December 11, 2026](https://www.retrosheet.org/fall2026release.html), about two and a half months after the regular season. Each release also corrects older seasons (9,171 games in that one). During 2027 neither will have the season being played. 2026 has the same gap today: Retrosheet has it and Lahman doesn't. So M7 replayed 2026 as if it were in progress, using only what would have existed, and checked it against Retrosheet. 2025 was replayed the same way.

The common public answer is the one used here: finished seasons from Lahman, and the current one refreshed daily from the MLB Stats API ([example](https://baseballdatahub.com/about/data-sources)).

## What the rehearsal found
`uv run saber rehearse --season 2026` repeats everything in this section except the game feeds, the July register and the run of today's pipeline.

| | 2025 | 2026 |
|---|---|---|
| Games | 2,430 | 2,429 |
| Batting lines in both sources | 50,887 | 51,708 |
| Pitching lines in both sources | 20,868 | 20,800 |
| Stats the same in every line | 41 of 42 | 40 of 42 |
| Lines that differ | 2 (catcher's interference) | 2 (interference), 1 (double plays) |
| Team records that differ on some day | 10 team-days, 4 suspended games | 2 team-days, 1 suspended game |

- **Lines on one side only:** Retrosheet also lists pitchers who never batted (about 20,600 a season, all without a plate appearance). The API lists two pitchers a season with no line in Retrosheet, none of whom faced a batter.
- **Suspended games:** our records lag until the game is finished, then agree. Retrosheet dates the game by the day it started.

**Without Lahman, today's pipeline leaves 2026 with no team names.** 347 of its 1,472 players, with 10.4% of plate appearances, have no name either.

**Rookies have no Retrosheet ID during the season.** In the Chadwick Register of July 1, 2026, 1 of the 152 players who had debuted had one. All 152 had an MLB ID. By October 2 everyone had both. The register is updated about once a month. In a replay to July 1, players without an ID had 6.4% of plate appearances and 5.8% of outs pitched.

**Two traps that raise no error:**
- The Athletics' Retrosheet code changed from OAK to ATH in 2025. Using the last Lahman season's codes dropped every one of their games.
- MLB labels a game "1 of a doubleheader" even when the other one was postponed. Retrosheet then numbers it as a single game, so a game ID built during the season can change.

**Last season's constants are close enough.** Average error, against the number the season's final constants give:

| Stat | 2025, last season's | 2026, last season's | Our own league averages to date |
|---|---|---|---|
| wOBA | 0.0002 | 0.003 | the same: the weights need play-by-play |
| FIP | 0.03 | 0.04 | 0.02 to 0.06 through May, 0.05 or less by mid-July |
| wRC+ (without the park) | 2.1 | 0.6 | 0.3 to 2.6 through May, 0.5 to 0.8 by mid-July |

Our own averages aren't reliably better, even in mid-July: by then wRC+ is as good or better in both years, but 2025's FIP is still worse.

**Game feeds can supply plays.** In ten 2025 games chosen to be awkward (a doubleheader, three suspended games, two of 13 innings):
- Hits by type, walks, strikeouts, steals, caught stealing and plate appearances all equal Retrosheet's.
- Outs and runners at the start of a plate appearance match Savant in all 768 compared. The first batter of an extra half inning was left out, because the feed doesn't list the free runner the same way.
- Pitch type differs on 9 of 3,093 pitches, and speed, spin and location on 6. Exit velocity and launch angle match on all 522 balls in play.
- Hit distance differs by more than a foot on 240 of 522. The feed has no exit velocity for foul balls and lacks 38 of Savant's rows, 36 of them automatic balls.

## Sources

| Input | During the season | After it | If it's late |
|---|---|---|---|
| Schedule, scores, standings | MLB schedule | Retrosheet | Show "through" the last complete day |
| Batting and pitching lines, team totals | MLB box scores | Retrosheet, then Lahman for season totals | Same |
| Plays (WPA, splits, wOBA by situation) | MLB game feeds | Retrosheet | Leave those stats out; the rest still work |
| Pitches, expected stats, bat speed | Savant | Savant | Leave Statcast stats out |
| Fielding and baserunning runs (WAR) | Savant | Savant | WAR stops at the last complete day |
| Constants and park factors | FanGraphs, weekly, with a dated copy each time | FanGraphs' final ones | Last season's, labeled |
| Team names, leagues, divisions, codes | MLB box scores, plus a small hand-checked list of codes in `reference/` | Lahman | Stop if a code is new or changed |
| Player names and IDs | MLB box scores, plus the Chadwick Register monthly | Lahman and the Register | Temporary ID |

| Source | How often during a season |
|---|---|
| MLB schedule, box scores and game feeds | Daily, plus the last seven days again |
| Savant pitches, fielding and baserunning | Daily; how soon after a game isn't confirmed |
| FanGraphs constants and park factors | Weekly |
| Chadwick Register | Monthly |
| Retrosheet | Not until about December |
| Lahman | Not until early the next year |

Not available during a season: a team's runners left on base (MLB's team figure adds up each batter's, so it is about twice as high), Retrosheet's broad count of times reached without an out, which would come from the feeds, and its pinch-hitter and pinch-runner flags. Fielding totals (errors, assists, putouts) are in the box scores but weren't tested.

## Rules
1. **Retrosheet is the source of truth (owner, Dec 31, 2026).** For any game both sources have, Retrosheet's record is the answer and the API's only checks it. `analytics.season_sources` gets a third value, `mlb`, for a season Retrosheet hasn't published. A season never mixes sources, and answers from `mlb` name it and call the numbers provisional.
2. **Key in-season games on `game_pk`,** which never changes. The Retrosheet-style ID is a label until Retrosheet publishes. This is an exception to hard rule 5.
3. **Temporary player IDs.** A player with no Retrosheet ID gets `mlb:` and the MLB ID, and is never dropped. "IDs that don't match" below says how he gets a real one.
4. **Fetch the last seven days again, every day.** MLB's scorer can change a call for 24 hours, and a change can be [requested for 72](https://www.mlb.com/glossary/rules/official-scorer). Seven days adds a margin, at about 105 box scores a night. Today a cached file is never fetched again, so this needs a refresh option.
5. **A day counts once it is complete:** every scheduled game is final or postponed, and each box score agrees with the score. Otherwise the day before stays the latest.
6. **Check for traps on every run:** team codes against last season's, players without an ID, and games without a match. A new or changed team code stops the load.
7. **The switch after the season:** when Retrosheet publishes, compare first with this same rehearsal, then replace the season. If the API has a finished game that Retrosheet lacks, the switch stops and lists it, so no game disappears unnoticed. Lahman takes over season totals when it arrives, as now.
8. **Refresh after each Retrosheet release:** twice a year, download every loaded season again and reload it, because a cached file is never replaced by itself. Report what changed.
9. **The clock never chooses data.** The daily command takes its dates from the schedule and the last loaded day, so hard rule 1 stands.

## IDs that don't match
Try each step in order, and stop at the first that gives one answer. Names are never used to match, only shown to the person who decides.

| Step | How | Result on 2026 |
|---|---|---|
| 1. Register | The Chadwick Register links the MLB ID to a Retrosheet ID | All 1,472 players with December's copy; 1 of 152 rookies with July's |
| 2. Game lines, once Retrosheet has the season | One Retrosheet player has an identical line in every game the MLB player appeared in, for the same team | 1,468 of 1,472 players, all 256 rookies included, and none wrong |
| 3. A person | The rest are listed with names and games. The answer goes in a small file in `reference/` | 4 players if step 1 is skipped: two had one line that fits several players, two had no full match |

Step 2 leaves out double plays and interference, the only stats that ever differed. It was tested by hiding the register's links and comparing the result with them.

| Case | Handling |
|---|---|
| During the season, no Retrosheet ID | Keep the temporary ID. Stats, leaders and search all work, because the MLB ID is stable |
| A real ID appears | Replace the temporary one everywhere in one transaction, and record the pair |
| Still no ID after the switch | Retrosheet's lines are the answer, under Retrosheet's ID. Savant data for that MLB ID is held out and reported until a person links it |
| One MLB ID with two Retrosheet IDs, or the reverse | Stop the load. The register has none today |
| A pitcher announced but never used | Leave him out: MLB lists him with no games played, and Retrosheet doesn't list him (two in 2026). Changed in M8: "faced no batter" was the wrong test, because Retrosheet has four pitchers in 2026 who played and faced nobody |
| A game with no match | Match on date, home team and game number, then check the away team and score, as `staging.game_matches` does now. Every 2025 and 2026 game matched |
| A team code that is new or changed | Stop the load and add the code by hand |

A table, `staging.unmatched_ids`, lists every open case with the step it reached, and `saber load` warns about it.

**For 2026 in M8:** step (a) treats 2026 as if Retrosheet and Lahman had not published it. It uses the July Register, temporary IDs and 2025's constants, in its own database. Step (b) then makes the switch in rule 7. After that, Retrosheet is the answer for every game.

## Build order for M8, step (a)
1. Schedule, box scores, temporary IDs and standard stats. This alone gives standings, leaders, wOBA, FIP and wRC+.
2. Savant pitches by day.
3. Game feeds, then WPA.
4. WAR last, because it needs all of the above.

`uv run saber in-season --season 2026 --register 2026-07-01 --check` builds what is done so far and compares it with Retrosheet.

**Done so far:** items 1 and 2, for both 2025 and 2026. Points 1, 2 and 3 below hold for the schedule, box scores and standard stats, and point 5 for the schedule and box scores. One player has a line only on Retrosheet's side: a pinch-runner whose only advanced stat is WPA, which needs the game feeds.

**How Savant loads (item 2).** Pitches load by finished game, not by calendar day. Savant files a suspended game under the day it started, so its pitches wait for the game to finish, and a game that isn't finished never counts. Games without pitches are listed, and only their Statcast stats are missing. On 2025, all 712,528 pitches find their game, teams and players. Without Retrosheet, bunts come from Savant's own description. It finds 1,230 of 1,268 and calls nothing else a bunt, so average exit velocity differs for about 35 batters and 35 pitchers, by 0.9 mph at most with 100 balls in play. xwOBA and hard-hit rate are the same. On 2026, all 716,792 pitches find theirs too, and 1,589 of 1,643 bunts. The game feeds in item 3 may supply the missing bunts.

**Step (a) is proven when:**
1. Standings and player lines equal Retrosheet's, with every difference explained.
2. Every player has a name and team, and the switch gives every temporary ID its real one.
3. With the final constants, wOBA, wRC+ and FIP equal the Retrosheet version, apart from the lines explained in 1.
4. WPA and WAR stay within design doc §10's limits against FanGraphs. If one misses, stop and ask the owner; don't change the limit.
5. Loading a day twice changes nothing.

## Terms and risk
- The API's notice allows individual, non-commercial, non-bulk use. MLB's website terms (last updated March 11, 2025) prohibit automated scripts. Neither names the API and scripts together, but the terms cover all of MLB Advanced Media's services. The owner accepted this for private use on Dec 30, 2026.
- One full season was about 2,600 requests. A day in season is about 15 games, plus the last week again.
- If MLB blocks the script, stop (hard rule 6). Finished seasons don't depend on the API.
- Whether API data can appear on a public site isn't settled. Decide it with the rest of M13's data rights.

## What this can't tell us
- The files were downloaded after the seasons ended, so they hold corrected numbers. How often MLB changes a box score, and how late, is unknown until a season is live.
- Early-season WPA and WAR weren't tested.
- The feed test is ten games.

## Decided (owner, Dec 31, 2026)
1. The sources and rules above, including rule 2's exception and the steps for unmatched IDs.
2. FanGraphs' constants are refreshed weekly during a season.
