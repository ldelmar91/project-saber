# Progress

_Updated at the end of every session. Newest session first._

## Status
| Milestone | State |
|---|---|
| M0 Repo, env, CLAUDE.md | ✅ Done (Dec 11, 2026) |
| M1 Ingestion and raw cache | ✅ Done (Dec 12, 2026), merged in PR #5 |
| M2 2025 warehouse from four sources: (a) Lahman and Retrosheet games, (b) plays and FanGraphs, (c) Savant and size report | ✅ Done (Dec 15, 2026): all seven validation checks pass. Its standings and season lines were built at the start of M3 |
| M3 Leaderboards, remaining Tier 1 metrics and small dashboard | ✅ Done (Dec 27, 2026): every Tier 1 metric and the Streamlit dashboard, merged in PRs #32 and #33; dashboard round 3 in #36, #37 and #38 |
| M4 Agent and context library | ✅ Done (Dec 28, 2026): built and merged (#40, #41, #42); first tuning pass from the owner's hands-on use done (Dec 28, 2026), `agent.md` and `examples.md` approved. Before M5: calculated advanced stats (PR 1 merged in #51; PR 2, WPA, merged in #52); our own WAR, with fielding, now shown everywhere; pitch-level questions (whiff rate, pitch outcomes) |
| M5 Golden-set eval and README | ✅ Done (Dec 28, 2026): golden set and scoring designed (design doc §10, #60); the 18 questions and their reference SQL (#61), and the `saber eval` runner (#62). First full run done on Sonnet 5.5, pitch-level rules added and the traps rerun; the judge now agrees with the owner on 18 of 18. Sonnet 5.5 passes 18 of 18 questions and 3 of 3 traps. After three more wording fixes, Sonnet 5.5, Sonnet 5.6 and Haiku 5.5 each pass 18 of 18 and 3 of 3 traps; the Ask tab now uses Sonnet 5.6 (#65). README written (#66) |
| M6 Quick wins: answer feedback, standings chart and a private Claude connector trial | ✅ Done (Dec 30, 2026): answer ratings built (#71); UX review done; the first of its six pull requests is merged (#72: ratings that keep the reason, and `saber ratings`) and so is the second (#73: the Ask page without a sidebar); the third is merged too (#75: a message after Stop), so is the fourth (#76: Standings and Explore clarity), so is the fifth (#77: season charts for the division races), and so is the sixth and last (#78: season charts for the wild-card races). The owner's cleanup list follows: a tab for each league is merged (#79), so is Cleanup 1 (#80: Glossary and tooltips); so is Cleanup 2 (#81: simpler controls); so is Cleanup 3 (#82: the chat panel); so is its follow-up (#83: a header for the open chat). so is Cleanup 4, the last one (#84: season first on player cards). The connector trial is done (#85, #86): 17 of 18 questions and 3 of 3 traps, written up in docs/CONNECTOR_TRIAL.md (#87) |
| S1 Approach study on 2025 | ✅ Done (Dec 31, 2026): approach can be measured, but one season couldn't show that its changes explain slumps. Labels weren't tested. Written up in studies/approach/REPORT.md |
| M7 Ingest design and rehearsal on 2025 and 2026 | ✅ Done (Dec 31, 2026): rehearsal run and the design approved ([docs/INGEST_DESIGN.md](docs/INGEST_DESIGN.md)), in PR #90 |
| M8 2026 as a season in progress, then history back to 2015, and careers | In progress: step (a) has schedule, box scores and temporary IDs, matching Retrosheet on every line of 2026, and the standard stats, which match too; so do Savant pitches (Dec 31, 2026); game feeds and WPA are next |
| S2 Approach test on 2026 | Not started; follows M8 |
| M9 Website decision | Not started; research can start any time |
| M10 New site, run locally | Not started |
| M11 Harder questions | Not started |
| M12 Daily updates, live | Not started; timing depends on the 2027 season |
| M13 Online version by invitation: website and Claude connector | Not started |

## Session log

### 2026-12-31: M8 step (a), Savant pitches
On branch `m8-savant-by-day`. Proven on 2025's cached files first, then the owner approved downloading 2026's 38 files (461 MB, about two minutes each).

**Done**
- `saber in-season` loads Savant pitches by finished game, so an unfinished or suspended game never counts early. Games without pitches are listed.
- Pitches find their game, teams and players without Retrosheet. Bunts come from Savant's description, in a new raw column (`des_says_bunt`). `saber transform` adds it, and nothing needs reloading.
- `saber fetch --source savant --season 2026` works.
- Fixed: teams had no short code (NYY, KCR) in a season in progress. They now keep last season's.

**Checked**
- 2025 built in season, against the real warehouse: all 712,528 pitches matched; the same players in every list; hard-hit rate the same, and xwOBA apart from one last-digit rounding. Average exit velocity differs for about 35 batters and 35 pitchers, because Savant's text misses 38 of 1,268 bunts (0.9 mph at most with 100 balls in play).
- 2026, with the July register: all 716,792 pitches in all 2,429 games matched, 107 batters and 150 pitchers on temporary IDs included. Home runs (5,575), strikeouts (40,700) and walks (16,337) add up to the box scores' totals. Per player and game, 28 lines differ, 8 for batters' strikeouts and 20 for pitchers' walks. That fits Savant crediting whoever finished a plate appearance, known from 2025, but wasn't traced case by case.
- 2026's bunts: 1,589 found, against Retrosheet's 1,643.
- Loading two days again changes nothing, in either season. The 2025 warehouse's `fct_pitches`, rebuilt, is identical.

**Not done or not checked**
- 2026's Statcast stats weren't compared with Savant's own leaderboards.
- `saber transform` hasn't been run in the main checkout. Run it there right after pulling `main`.
- After the switch, a season with Retrosheet but no Lahman can't match Savant's games. That is step (b).

**Next**
1. Game feeds, then WPA. Build on the ten 2025 feeds M7 cached first, then ask before downloading about 2,400 for 2026.
2. WAR, which also needs 2026's Savant fielding and baserunning files (ask first).

### 2026-12-31: S1 finished
The report is [studies/approach/REPORT.md](studies/approach/REPORT.md). **We couldn't show, with one season, that changes in approach explain slumps.**

**Done**
- Stage 1's checks, run once on the held-back hitters with frozen code (`1f18205`). They agree with the building half on every check: approach is measured well and stable, and only bat speed was shown to move.
- The public report.

**Decisions made (owner)**
1. Finish S1 after Stage 2: run the held-back check for Stage 1 only, and write the report. Stage 3 (labels) was not run.

**Not done or not checked**
- The held-back hitters were not used for Stage 2, so their link between approach and results is still unseen.
- The luck check was never built. It would have been needed for labels.
- The data tests (`-m data`) were not run: no warehouse SQL or metric changed.

**Next**
1. Carry on with M8 step (a): see the M8 entries below.

**Open questions**
- Design doc §12.23, what Saber should do with the study. Recommended: nothing yet. No label was tested, and the approach score didn't pass as an explanation of results.
- S2 was planned as a test of S1's labels on 2026. With no labels, what should it be? Recommended: after M8, repeat the "when" test on more seasons first, and keep 2026 unseen until that passes. This would change the brief and the design doc.
- PLAN.md says Saber should use chase and whiff rate if they do as well as the score. Recommended: don't, for the reasons in the entry below.
- The open questions in the entries below still stand, apart from how to end S1.

### 2026-12-31: S1 Stage 2, the result
**Stage 2 did not pass: "who" fails and "when" is "can't tell".** Details, variations and the review are in [ATTEMPTS.md](studies/approach/ATTEMPTS.md).

**Done**
- Both real tests, run once on the building half with code frozen at `40861e7`. "Who": r of 0.225, where 0.3 was needed; chase and whiff rate together got 0.227. "When": r of 0.009, where 0.10 was needed.
- A fresh AI review. It found no bug, and both results stand.

**Found**
- Approach does go with better results in unseen games, but only moderately. The true link is about 0.47 (0.24 to 0.70).
- The 0.3 mark was hard to reach: half a season of wOBA is so noisy that a perfect link would show about 0.48.
- Contact may be overcharged when comparing hitters. New weights would need unseen data.
- "When" had almost no signal to work with in one season.

**Corrected**
- The log first gave a chance level from a single shuffle. A dated correction gives the right figures.

**Not done or not checked**
- The held-back hitters haven't been opened.
- The luck check isn't built.
- The data tests (`-m data`) were not run: no warehouse SQL or metric changed.

**Next**
1. The owner decides how to end S1. By the plan, Stage 3 doesn't open. Recommended: run Stage 1's checks once on the held-back hitters, write `REPORT.md`, and come back to "when" after M8 loads more seasons.

**Open questions**
- PLAN.md says Saber should use chase and whiff rate if they do as well as the score. Recommended: don't. Their fitted weights reward missing more, and they do worse on hitters not used to fit them.
- The open questions in the entries below still stand.

### 2026-12-31: S1 Stage 2, two changes to the plan
Planning docs only. Neither of Stage 2's tests has been run on real results.

**Decisions made (owner), now in PLAN.md**
1. If the "when" test misses its 0.10 mark, the result is "can't tell" (§7). The "who" test still passes or fails.
2. A hitter's normal isn't pulled toward the league average in the "when" test (§5). Labels still use the pull.

**Not done or not checked**
- The luck check isn't built.
- The data tests (`-m data`) were not run: no SQL or metric changed.

**Next**
1. Stage 2's real tests, once, then a fresh review. Stop for the owner.

**Open questions**
- If "when" ends in "can't tell", does the study wait for M8's extra seasons before Stage 3? Recommended: yes. Bat speed isn't available for the older seasons.
- The open questions in the entries below still stand, apart from what a failed "when" test means.

### 2026-12-31: S1 Stage 2, the dry run
Neither test has been run on real results.

**Done**
- `studies/approach/dry_run_stage2.py` measures what Stage 2's tests can detect, on shuffled games with planted effects. It takes about 25 seconds. Results are in [ATTEMPTS.md](studies/approach/ATTEMPTS.md).

**Found**
- The "who" test passes at least 80% of the time if the true link between approach and wOBA is about 0.65 or more.
- The "when" test would almost surely miss a real effect. Stage 1 suggests monthly changes in approach are under about 0.15 runs per 100 pitches, worth about 7 points of wOBA. The test would find that 2% of the time.

**Decisions made (owner)**
1. A hitter's normal is not pulled toward the league average in the "when" test. PLAN.md §5 doesn't say so yet.
2. The three smaller choices in the entry below.

**Not done or not checked**
- The luck check isn't built.
- The data tests (`-m data`) were not run: no warehouse SQL or metric changed.

**Next**
1. The owner decides the open question below. Then PLAN.md records it and the unpulled normal, before anything is run.
2. Stage 2's real tests, once, then a fresh review.

**Open questions**
- What should a failed "when" test mean? Recommended: add a "can't tell" outcome, as Stage 3 has, keep the 0.10 mark, run both tests once, and hold Stage 3 until M8 loads more seasons unless "when" passes. Bat speed isn't available for the older seasons.
- The open questions in the entries below still stand, apart from the pulled normal.

### 2026-12-31: S1 Stage 2, the two tests are built
Neither test has been run on real results. On the real data, only periods were counted.

**Done**
- `studies/approach/stage2.py` holds the "who" and "when" tests, and `sql/06_discipline.sql` adds chase and whiff by game. Stage 1's scores are unchanged.
- Made-up seasons with known answers show that both tests find real effects, and that "when" isn't fooled by luck shared within a game or by good hitters staying good.
- The building half has 645 periods from 154 hitters, close to the plan's 650.

**Choices the plan left open (for the owner to confirm)**
1. A hitter's normal comes from his other odd games on one side and his other even games on the other. Otherwise both sides would share games, and their luck.
2. Chase and whiff are combined with the best weights for these hitters, which makes them a little harder to beat.
3. A chase is a swing outside the zone on the study's own 7 by 7 grid.

**Found**
- Splitting a 400-pitch period into odd and even games leaves about 52 plate appearances of wOBA on each side, not the 100 the plan mentions. The dry run will show whether that is enough.

**Not done or not checked**
- The luck check isn't built.
- The data tests (`-m data`) were not run: no warehouse SQL or metric changed.

**Next**
1. The owner decides the open question below.
2. Stage 2's dry run on planted data, then stop before the real run.

**Open questions**
- PLAN.md §5 pulls a hitter's normal toward the league average. Leave that out of the "when" test? Recommended: yes. On made-up seasons where nobody changes, pulling adds a false correlation of up to about 0.035, against a mark of 0.10. Labels would still use it.
- The open questions in the entries below still stand, apart from whether to go on to Stage 2.

### 2026-12-31: S1 Stage 1, the result
**Stage 1 passes its marks, but only bat speed was shown to move.** Details, every variation and the review are in [ATTEMPTS.md](studies/approach/ATTEMPTS.md).

**Done**
- The real checks, run once on the building half with code frozen at `2ee9d19`. Measured well: 0.66 decisions, 0.63 contact, 0.98 bat speed. Stable: 0.45 for the approach score, against 0.20 for wOBA. Moves: swing beat 100% of shuffles, decisions 69% and contact 25%.
- A fresh AI review. The pass stands. Its main objections were accepted, and three key numbers were rechecked separately.

**Found**
- Bat speed's movement is small (about 0.3 mph a month), comes from some hitters, and fades within about 25 games.
- No movement was detected in decisions, contact or the combined score. Small or short changes could still be there.

**Decisions made (owner)**
1. Check 3's mark went from 95% to 98.3% of shuffles, before the run. PLAN.md records it.
2. A variation that shuffles whole series was added.

**Not done or not checked**
- The luck check isn't built.
- The individual pitchers a hitter faced weren't tested as an explanation.
- The held-back hitters haven't been opened.
- The data tests (`-m data`) were not run: no warehouse SQL or metric changed.

**Next**
1. The owner decides whether to go on to Stage 2. If yes: build its tests, then its dry run, and stop before the real run.

**Open questions**
- Should labels use bat speed separately from the combined score? Decide before Stage 3.
- The open questions in the entries below still stand, apart from the dry run's two, which are settled above.

### 2026-12-30: S1 Stage 1, the dry run
No check has been run on the real order of games.

**Done**
- `studies/approach/stage1.py` holds Stage 1's three checks, and `sql/05_games.sql` adds wOBA by game.
- `studies/approach/dry_run.py` measures what the checks can detect, on shuffled games with planted changes. It takes about 30 seconds. Results are in `studies/approach/ATTEMPTS.md`.

**Found**
- Checks 1 and 2 work: a true correlation about 0.05 above the mark passes at least 80% of the time.
- Check 3 finds a small drift in every hitter, but misses short slumps in a few hitters unless they are large.
- Check 3 passes 15.6% of the time when nothing has changed, because any one of three parts can pass it.

**Decisions made (owner)**
1. Go on with the six scoring choices in the entry below.

**Choices the plan left open (for the owner to confirm)**
1. Check 1 uses every stretch of a season with 400 pitches in both odd and even games, not one stretch per hitter.
2. Check 3 measures the average squared change, and counts well-measured months for more.

**Not done or not checked**
- The luck check isn't built. Stage 2 or later needs it.
- One plate appearance in 75,234 is missing from wOBA by game, because none of that game's pitches to the hitter was scored.
- The data tests (`-m data`) were not run: no warehouse SQL or metric changed.

**Next**
1. The owner decides the two open questions below.
2. S1 Stage 1: run the three checks once, log them, then a fresh review.

**Open questions**
- Raise check 3's mark from 95% to 98.3% of shuffles, so chance alone passes about 5% of the time? Recommended: yes.
- Add a logged variation that shuffles whole series instead of single games, to see whether parks and opponents explain a pass? Recommended: yes.
- The open questions in the entries below still stand.

### 2026-12-30: S1 Stage 1, decisions, contact and swing
The three parts are built. None of Stage 1's checks has been run, and nobody's score has been looked at.

**Done**
- `studies/approach/score.py` runs `sql/02` to `04` and writes one row per hitter and game to `data/studies/approach/approach.duckdb` (private). It takes a few seconds.
- Building half: 154 hitters, 19,171 hitter-games and 293,563 pitches. The counts match the warehouse. 0.8% of their pitches are left out, by the plan's rules.
- 21 tests on made-up pitches check each part against answers worked out by hand. They also check that a hitter's own results never change his score, and that held-back hitters set no average.

**Choices the plan left open (for the owner to confirm)**
1. Hitters with under 1,000 pitches get no score but help set the averages.
2. A miss costs the difference between a swing that touches the ball and one that misses, in the same count.
3. The value of 1 mph of bat speed (about 0.004 runs a swing) compares misses with misses and contact with contact, so a miss isn't charged for twice.
4. A swing with no bat speed, or under 50 mph, counts as average in the swing part.
5. Shrinkage goes from pitch type, to all pitch types, to the wider area in that count, to that area in any count. The areas are rings: middle, rest of the zone, just outside, farther out.
6. Eephus, knuckleball and unknown pitches (0.3%) are a fourth pitch group.

**Not done or not checked**
- Luck and wOBA aren't built yet. Stage 1 needs wOBA for its second check.
- Subtracting each month's league average belongs to "normal" (PLAN.md §5), so it isn't in these scores.
- The data tests (`-m data`) were not run: no warehouse SQL or metric changed.

**Next**
1. S1 Stage 1: the owner confirms the choices above, then the dry run on planted data. Stop for the owner before the real checks.

**Open questions**
- The open questions in the entries below still stand.

### 2026-12-30: S1 Stage 1, the hitters are split
Only the split. No score or result was calculated.

**Done**
- `studies/approach/split.py` and `sql/01_split.sql` choose the held-back hitters as PLAN.md §6 says. The list is private, in `data/studies/approach/split.csv`. The script never replaces it: a later run only checks that it comes out the same.
- 154 hitters in each half, with all six examples in the building half. Every group of batting side and pitches seen is even to within one hitter.

**Choices the plan left open**
1. Low, middle and high pitches seen are thirds of all 308 hitters, not of each batting side.
2. The 1,000-pitch minimum counts every pitch, including the few kinds that scoring leaves out. That is how the plan's 308 was counted.
3. When a group has an odd number, the extra place alternates between the halves.

**Not done or not checked**
- The data tests (`-m data`) were not run: no warehouse SQL or metric changed.

**Next**
1. S1 Stage 1: build decisions, contact and swing, tested on made-up rows. Then the dry run on planted data, and stop for the owner before the real checks.

**Open questions**
- The open questions in the entries below still stand.

### 2026-12-30: S1, the approach study's plan
No score or result was calculated: only rows were counted.

**Done**
- [studies/approach/PLAN.md](studies/approach/PLAN.md): the method, what counts as normal, the held-back half and the pass marks.
- Read the earlier research. Approach scores exist, and most apparent changes within a season are noise. We found no public study that compares a hitter with his own normal and tests the order of changes against shuffled seasons.
- Added the `/study` skill, approved by the owner, and `tests/test_studies.py`, which fails if a data file or notebook is under `studies/`.

**Decisions made (owner)**
1. The plan and its pass marks are approved.
2. In S1, labels may use league averages from other hitters' whole 2025 season. A hitter's own data still stops before that day.
3. Six example hitters, found by a web search, go in the building half. They are illustrations, not evidence.

**Not done or not checked**
- SEAGER's article and the closest earlier study (March 2026) are paywalled, so we can't claim to be first. Some other sources were read only in part.
- The examples' figures are unchecked.
- The data tests (`-m data`) were not run: no SQL or metric changed.

**Next**
1. S1 Stage 1: split the hitters, build the three parts, do the dry run on planted data, then run the stage's checks.

**Open questions**
- Stage 3 may end in "can't tell": each half has only about 43 useful cases if the labels are noise.

### 2026-12-31: M8 step (a), standard stats for 2026
On branch `m8-standard-stats`. No downloads.

**Done**
- wOBA, wRC+, FIP, ISO, BABIP, BB%, K% and BB/K are now counted from the game tables, not from the plays, so they work with box scores alone. WPA still needs plays.
- A season in progress uses the last constants and park factors FanGraphs published. `published_season` in `season_constants` and `park_factors` says which season they are from. A finished season never borrows any.
- Metrics no longer say `retrosheet` for every date range, standing and advanced stat. They name `season_sources.games_source`: `retrosheet`, `mlb`, or both when the dates cross.
- `saber in-season --check` now also compares the standings, season lines and advanced stats with Retrosheet, and measures the error last season's constants cause.
- Fixed: two teams a player joined in the same place (12 players in 2025) could be listed in either order.

**Checked**
- Plays and game tables give the same counts for all 71,550 batting and 20,868 pitching lines of 2025.
- 2025's Tier 1 metrics: 202 calls, 33,312 rows, the same before and after, except the team order fixed above.
- 2026 and 2025 with their final constants: every standing, season line and advanced stat equals the Retrosheet version. One 2026 player is missing: a pinch-runner whose only stat is WPA.
- 2026 with 2025's constants: wOBA is 0.0025 off on average (0.004 at most), wRC+ 0.14 (1) and FIP 0.04 (0.04), as the design expected.

**Not done or not checked**
- An answer doesn't say yet that a season's constants are last season's. Only the tables do. Settle it before 2026 reaches the app.
- 2025 can't be run on 2024's constants: 2024's park factors were never downloaded. Its stats are blank until the final constants load.
- `context/metrics.md` still says these stats come from `fct_plays`. The numbers are the same, but change it with the next approved context edit.

**Next**
1. After merging, run `uv run saber transform` in the main checkout: the metrics need the new columns.
2. M8 step (a), Savant pitches by day. Ask the owner before downloading 2026's Savant files, FanGraphs leaderboards and about 2,400 game feeds.

**Open questions**
- The open questions in the entries below still stand, apart from adding `mlb` to `context/schema.md`, now done.

**Decisions made (owner)**
- Approved the `context/schema.md` change: the new columns, and `mlb` numbers are called provisional.

### 2026-12-31: M8 step (a), schedule, box scores and temporary IDs
Built in the `m8-in-season` worktree while S1 runs in the main checkout. No downloads.

**Done**
- Copied M7's 2,662 new files into the main checkout's `data/raw/`, checked byte for byte. M7's originals are still in its worktree.
- `saber in-season` builds a season in its own database (`data/in_season/`) from MLB's schedule and box scores, last season's Lahman and a dated Chadwick Register. `--check` compares every line with Retrosheet, which stays in a second database.
- Seven staging models hold MLB's lines under the warehouse's column names. The game tables, players, teams and season totals use them only for a season Retrosheet hasn't published, labeled `mlb`.
- Games are keyed `mlb:` plus `game_pk`, and players without a Retrosheet ID `mlb:` plus their MLB ID. `staging.unmatched_ids` lists those players.
- A day loads only when it is complete, each score agrees, and every team code is the one in `reference/mlb_team_codes.csv`. The register stops the load if an ID has two links.

**Checked**
- 2026, with the July register: all 2,429 games, 72,295 batting lines and 20,800 pitching lines are in both. Three batting lines differ, the ones M7 found (two interference, one double play). 255 players had a temporary ID; December's register replaces them all. Nobody lacks a name.
- 2025 the same way: two interference lines differ, and nothing else.
- Loading two days of 2026 again changes no row in any table.
- The 2025 warehouse, rebuilt with this code: all 28 analytics tables are the same as before (to 7 decimals).
- All default tests pass, and the data tests pass on that rebuilt copy.

**Found**
- MLB's team "left on base" isn't the team's: it adds up each batter's. It is left blank.
- "Faced no batter" would have dropped four real pitching lines. The rule is now "no games played".

**Not done or not checked**
- The metrics still say `retrosheet` as the source for date ranges, standings and advanced stats. Fix that with the standard stats, before `mlb` rows can reach an answer.
- Fetching the last seven days again (rule 4) isn't built.
- How a suspended game looks before it resumes is a guess: the cached files only show finished ones.
- A newcomer has no batting or throwing side, height or debut date.

**Next**
1. M8 step (a): standard stats for 2026 (wOBA, FIP, wRC+) with 2025's constants, and the source labels above.
2. Ask the owner before downloading 2026's Savant files, FanGraphs leaderboards and about 2,400 game feeds.

**Open questions**
- `context/schema.md` says `season_totals_source` is `lahman` or `retrosheet`. Add `mlb` when 2026 gets near the app? It needs the owner's approval. Recommended: yes, with the standard stats.
- The open questions in the entries below still stand.

### 2026-12-31: replan, prove 2026 without Retrosheet and Lahman first
Planning docs only.

**Decisions made (owner)**
1. M8 runs in three steps: (a) 2026 from in-season sources only, (b) Retrosheet and Lahman for 2026, (c) the backfill from 2024 to 2015. Reason: 2027 will have neither source while it is played.
2. The MLB Stats API may supply stats for a season Retrosheet hasn't published. This widens hard rule 1.

Rejected: loading 2026 straight from Retrosheet (2027's pipeline stays unproven); history first (it has no deadline).

**Found**
- With today's code, Lahman, FanGraphs and both Savant sources refuse to load 2026. The tables still build without an error, but no game matches MLB's IDs, no team has a name and 347 of 1,472 players have none.
- The 2026 Savant files and FanGraphs leaderboards were never downloaded.
- The approach study reads `SEASON` from the shared settings. Keep it at 2025, or S1 would read 2026.

**Not done or not checked**
- How soon Savant updates after a game, and how often FanGraphs updates its constants.

**Next**
1. M8 step (a): copy the 2026 files, then schedule, box scores and temporary IDs. No new downloads.
2. Ask the owner before downloading 2026's Savant files, FanGraphs leaderboards and about 2,400 game feeds.

**Open questions**
- Should the golden questions be fixed to 2025? Decide before 2026 is in the app. Recommended: yes.
- The open questions in the entries below still stand.

### 2026-12-30: M7, rehearsing a season without Lahman
Done in its own worktree while S1 runs in the main checkout.

**Done**
- `saber rehearse` replays a cached season a day at a time in its own database, without that season's Lahman, and compares it with Retrosheet. `backfill` and `verify` take `--season`.
- Downloaded 2026: MLB schedules and 2,429 box scores, Retrosheet's file, and FanGraphs' constants and park factors. Also ten 2025 game feeds and two older copies of the Chadwick Register. All are in this worktree's `data/`, not the main one.
- The design for a season in progress: [docs/INGEST_DESIGN.md](docs/INGEST_DESIGN.md).

**Decisions made (owner)**
1. Script the MLB Stats API, daily pulls included, for private use. Reason: Saber is personal and will never make money.
2. Rehearse on 2026 too, because Lahman doesn't cover it yet, just as it won't cover 2027.
3. Retrosheet is the source of truth for every game that both it and the MLB API have (Dec 31, 2026). Settle how unmatched IDs are handled before loading 2026 into the warehouse.
4. The ingest design is approved, including the steps for unmatched IDs, keying games in progress on `game_pk`, and refreshing FanGraphs' constants weekly.
5. The online version (M13) is for people the owner invites, not the wider public. Reason: to learn to run an application beyond one laptop without strangers spending the Claude API budget.

**Found**
- Box scores match Retrosheet on 41 of 42 stats in every 2025 line, and 40 of 42 in 2026.
- On July 1, 2026, 1 of 152 rookies had a Retrosheet ID; all had an MLB ID.
- Retrosheet publishes twice a year, and a finished season first appears in December.
- Identical game lines alone link all 256 of 2026's rookies to the right Retrosheet ID.
- Two traps raise no error: a team code that changes (OAK to ATH), and a doubleheader label left on a single game.

**Not done or not checked**
- How often MLB corrects a box score, and how late. The files were downloaded after the seasons.
- The data tests (`-m data`) were not run: no warehouse SQL or metric changed.

**Next**
1. M8 starts with 2026: the Chadwick Register and the ID rules first, then the other sources. Copy the 2026 files from this worktree's `data/` before deleting it.

**Open questions**
- How do invited people get in (M13)? A login key for each person is the leaning.
- The open questions in the entries below still stand.

### 2026-12-30: replan, original insights about players
Planning docs only.

**Decisions made (owner)**
1. Saber aims for insights that aren't widely published, starting with why a hitter is slumping or improving. Reason: that is value a generic AI can't give.
2. The analysis covers swing quality as well as decisions, because injuries and mechanics affect results too.
3. Players get labels at points in time. A label says what is happening now, and gives odds only if they pass a test on unseen data.
4. A small 2025 study (S1) follows M6. S2 tests it on 2026 after M8.
5. The study's method and findings are public. Data stays out of git.
6. Saber is compared with Google's AI Mode in M11.

Rejected: keeping the plan as it was (the idea stays untested until M11); growing the evals now (few saved chats to review); a three-way test with a version of Saber without context (the owner wants the Google comparison); waiting for M8 (older seasons load before we know if the idea works); a private repo (not needed).

**Found**
- `fct_pitches` already has expected batting average, pitch location and run value for 2025, and bat speed for most swings.
- Public approach stats exist (SEAGER, Process+), so the score alone wouldn't be new.

**Not done or not checked**
- The search for earlier research was quick. S1 starts with a fuller one.

**Next**
1. S1: a `/study` skill, then the study plan for the owner's approval.

**Open questions**
- Design doc §12.23.
- The open questions in the entries below still stand.

### 2026-12-30: M6 finished, full team names in answers
The connector trial's write-up is merged (#87). This settles its two open questions.

**Done**
- `agent.md` asks for full team names when the rows are teams, with codes only as an extra. This changes the Ask tab too.
- `context/connector.md` is approved, with the same wording. `context/README.md` now shows it and `agent.md` as approved.

**Decisions made (owner)**
1. Both changes above.

**Checked**
- The standings question, three times each way on Sonnet 5.6: right every time, with full names, through the connector and through our own agent ($0.18).
- All tests pass. The data tests (`-m data`) were not run: no SQL or metric changed.

**Not done or not checked**
- The other 17 golden questions on the new wording.
- Whether Claude picks Saber unprompted in Claude Desktop.

**Next**
1. M7: ingest design and the 2025 rehearsal.

**Open questions**
- The open questions in the entries below still stand, apart from the connector trial's two.

### 2026-12-30: M6, connector trial results
`saber eval --connector` is merged (#86). This writes up the trial: [docs/CONNECTOR_TRIAL.md](docs/CONNECTOR_TRIAL.md).

**Done**
- All 54 answers through the connector: 17 of 18 questions and 3 of 3 traps. Our own agent, rerun on the same `context/`: 18 of 18 and 3 of 3, for $1.33.
- The owner set up Claude Desktop and asked five of the questions. Four were right. The fifth gave some teams only as codes, the same problem as the scored run's one failure.
- Setup steps in `docs/CONNECTOR.md` corrected for the current Claude Desktop settings.

**Not done or not checked**
- Whether Claude picks Saber unprompted: the five Desktop questions were in one chat that began with "Use Saber".
- No code changed. All tests pass; the data tests (`-m data`) were not run.

**Next**
1. The owner decides on the two open questions below, then whether M6 is done.
2. M7: ingest design and the 2025 rehearsal.

**Open questions**
- Should `agent.md` ask for full team names in standings? Recommended: yes. It affects the Ask tab too.
- `context/connector.md` still says draft. Does the owner approve it? Recommended: yes.
- The open questions in the entries below still stand.

### 2026-12-30: M6, asking the golden set through the connector
The connector's server is merged (#85). This is the second pull request for the trial.

**Done**
- `saber eval --connector` asks the golden questions in Claude Code, with Saber's connector as its only tools. Answers and grading use the owner's Claude plan, not the API. It stops rather than spend API money.
- `--only` picks questions by id.
- The summary shows which guide topics Claude read and which questions used `run_sql`.

**Checked**
- Three questions, once each, on Sonnet 5.6 at low effort: a simple stat, one that needs SQL, and a trap. All three were right, in 9 to 15 seconds. Claude read `rules` first every time, and `schema`, `examples` and `metrics` before writing SQL.
- A two-turn chat keeps its context.
- All tests pass. The data tests (`-m data`) were not run: no SQL or metric changed.

**Not done or not checked**
- The other 15 questions, and any repeats. Three answers are too few to compare with our own agent.
- Claude Desktop.

**Next**
1. All 54 answers through the connector: `uv run saber eval --connector --yes`.
2. Rerun our own agent on today's `context/` (about $1.30). Ask the owner first.
3. The owner asks about five questions in Claude Desktop, then the comparison is written up.

**Open questions**
- `context/connector.md` still says draft. Does the owner approve it?
- The open questions in the entries below still stand.

### 2026-12-29: M6, the connector trial's local server
Cleanup 4 is merged (#84). This is the first of two pull requests for the private connector trial (design doc §9 and §12.22).

**Done**
- `saber mcp` offers the agent's eight tools to a Claude app on this computer. The app's model does the thinking, so Saber makes no Claude API calls.
- A `guide` tool returns the `context/` files one topic at a time, because they are too long for a connector's instructions.
- `context/connector.md` holds the short instructions a Claude app gets. It is a draft.
- Setup steps for Claude Desktop are in `docs/CONNECTOR.md`.

**Decisions made (owner)**
1. Do the full trial now, not a smaller one: all 18 questions, scored, plus a hand check. The plan is in design doc §9.
2. The MCP Python SDK is approved. It adds eight packages, including itself.
3. Tool results may go through the owner's Claude plan for the trial.

**Checked**
- All 888 tests pass. The data tests (`-m data`) were not run: no SQL or metric changed.
- Over a real connection from another folder, with the 2025 database: starting takes about 5 seconds, and each call tried took under half a second.
- Claude Code connected on the Claude plan, received the whole instructions and read a whole guide. No stats were sent.

**Not done or not checked**
- Claude Desktop, and whether it passes a connector's instructions to its model.
- The golden questions. None has been asked through the connector yet.

**Next**
1. The owner reads `context/connector.md` and sets up Claude Desktop.
2. PR 2: `saber eval` asks through the connector. Try three questions, then all 54 answers, and rerun our own agent on today's `context/` (about $1.30).
3. The owner asks about five questions in Claude Desktop, then the comparison is written up.

**Open questions**
- The open questions in the entries below still stand.

### 2026-12-29: Cleanup 4, season first on player cards
Cleanup 3's follow-up is merged (#83). This is Cleanup 4 (C7) in `ux-reviews/2026-12-29-thorough/cleanup-notes.md` (gitignored), the last of the owner's cleanup list.

**Done**
- Season is the first column of every table on a player card: Standard, Advanced, Statcast, and "Also batted" or "Also pitched". It reads 2025, not 2,025.
- A traded player's season repeats on each team's row and on the total. Date ranges show it too; the dates stay above the tables.
- Tables on Teams and Leaders are unchanged.

**Checked**
- All tests pass. The data tests (`-m data`) were not run: no SQL or metric changed.
- In the browser pane with the real 2025 data on the dark theme: a traded batter's card at 1024 px and 375 px, a batter who also pitched over a date range at 1024 px, and a team's table at 1024 px.

**Not done or not checked**
- At 1024 px, the new column pushes the last Standard batting columns (BB and SO, and part of CS for a traded player) off the right edge. The table scrolls sideways to them.
- The light theme, a real phone, and a window confirmed to be visible.
- One row per season waits for more seasons (M8). Decide then how the period bar works with it.

**Next**
1. M6's private connector trial. Ask the owner before adding the MCP Python SDK.

**Open questions**
- The open questions in the entries below still stand.

### 2026-12-29: Cleanup 3 follow-up, a header for the open chat
Cleanup 3 is merged (#82). These are the owner's small changes after using it.

**Done**
- The open chat has a header, "Ask Saber", level with "Chat history". "New chat" is at the right of the same line.
- The sample questions under an empty chat are gone.
- The question box's hint is "Try: Whose slider gets the most swings and misses?".
- The README's Ask screenshot shows the new header.

**Decisions made (owner)**
1. No sample questions to click. This reverses the starter questions from #46; the hint gives the one example.

**Choice to confirm (owner)**
1. The hint starts with "Try:" instead of "Ask a question, such as:", which cut off the end of the longer question on a narrow window.

**Checked**
- All tests pass. The data tests (`-m data`) were not run: no SQL or metric changed.
- In the browser pane with made-up chats, on the dark theme, at desktop and phone widths.

**Not done or not checked**
- On a phone the hint still loses its last word, "misses?".
- The light theme and a real phone.

**Next**
1. Cleanup 4, then M6's private connector trial. Ask the owner before adding the MCP Python SDK.

**Open questions**
- The open questions in the entries below still stand.

### 2026-12-29: Cleanup 3, saved chats in a side panel inside Ask
Cleanup 2 is merged (#81). This is Cleanup 3 (C6) in `ux-reviews/2026-12-29-thorough/cleanup-notes.md` (gitignored). The owner saw a rough version, then simplified it.

**Done**
- "Chat history" is at the left of Ask, with a dividing line between it and the open chat. It stays in view when a chat is opened or deleted, and a long list scrolls inside it.
- "New chat" is above the open chat.
- There is a "Last 7 days" group between Yesterday and Earlier.
- On a phone, the history is under the open chat, so the question box is still on the first screen. The page knows a phone by "Mobi" in the browser's User-Agent.
- The README's Ask screenshot shows the new layout.

**Decisions made (owner)**
1. The panel replaces the "Past chats" popover from the UX review's PR 2 (2a, #73). It is inside the Ask tab, not Streamlit's sidebar, so the title and tabs don't move.
2. The panel can't be hidden. This reverses the "collapses" part of C6: the Streamlit version doesn't need it. More improvements wait for the website (M10).
3. The history scrolls away with the page in a long chat. Pinning it would need custom CSS.

**Choice to confirm (owner)**
1. The history under the open chat on a phone. Without a way to hide it, it would push the question box off the first screen.

**Checked**
- All tests pass. The data tests (`-m data`) were not run: no SQL or metric changed.
- In the browser pane with made-up chats and a fake agent, on the dark theme, at 1024 px and 375 px: the layout and opening a chat. Asking and deleting were checked in the version before the owner's changes, and by the tests since.
- The screenshot repeats the answer from the earlier one. Its numbers match `analytics.fct_plays`. The other chat titles are examples.

**Not done or not checked**
- On a phone, opening a chat from the history leaves the page scrolled down, so the reader scrolls up to see it.
- The light theme, a real phone, and a window confirmed to be visible. A tablet or a narrow desktop window may show the history above the open chat.

**Next**
1. Cleanup 4: season as the first column on player cards.
2. M6's private connector trial. Ask the owner before adding the MCP Python SDK.

**Open questions**
- The open questions in the entries below still stand.

### 2026-12-29: Cleanup 2, fewer pickers and dropdowns instead of radio buttons
Cleanup 1 is merged (#80). This is Cleanup 2 (C4 and C5) in `ux-reviews/2026-12-29-thorough/cleanup-notes.md` (gitignored).

**Done**
- "Open a team's page" (Standings) and "Open a player's card" (Leaders and Teams) are gone. Ticking a row still opens the team or player, and a line above the tables says so.
- Stats, Type and Period are dropdowns. On Leaders, all five choices fit in one row on a desktop screen and stack on a phone. A two-way player's card keeps its buttons.
- A "?" beside Type explains Standard, Advanced and Statcast.
- The README's Explore screenshot shows the new page.

**Decisions made (owner)**
1. The extra pickers go. This reverses 4b from the UX review's PR 4 (#76), which added the team picker for keyboard users.
2. The "Tick the box" line is above the tables on every view, because under a Top 100 table nobody would see it.
3. "Quick period" is now "Quick dates", since it sits beside Period.

**Checked**
- All tests pass. The data tests (`-m data`) were not run: no SQL or metric changed.
- In a visible window with the real 2025 data on the dark theme, at 1024 px and 375 px. On a phone, the table's toolbar covered the "Tick the box" line, so the line is above the heading.
- With only the keyboard: Tab into a table, the arrow keys, then Shift+Space opened a team from Standings and a player from Leaders. On Teams, only moving between rows was checked.

**Not done or not checked**
- Nothing on the page mentions Shift+Space. After opening a table's own "Show/hide columns" menu by keyboard, the arrow keys stopped working in that table until the page was reloaded. The Team and Player pickers still work from the keyboard.
- The light theme and a real phone.

**Next**
1. Cleanup 3: past chats in a side panel inside Ask. Try a rough version first and show the owner.
2. Cleanup 4, then M6's private connector trial. Ask the owner before adding the MCP Python SDK.

**Open questions**
- The open questions in the entries below still stand.

### 2026-12-29: Cleanup 1, Glossary as a main tab and shorter tooltips
The league tabs are merged (#79). This is Cleanup 1 (C1 to C3) in `ux-reviews/2026-12-29-thorough/cleanup-notes.md` (gitignored).

**Done**
- The main tabs are Ask, Explore and Glossary. Explore keeps its view, dates and choices during a visit to Glossary, as it does for Ask.
- Tooltips show a stat's full name and meaning only. The Glossary has "Good", and now "Better: higher" or "lower" too.
- The "What do these columns mean?" button is gone from every view, with the code only it used. The source lines stay.
- The README lists the Glossary on its own.

**Decisions made (owner)**
1. Tooltips keep the full name, and definitions keep their wording, even where one says "better" (such as wRC+). `context/glossary.md` is unchanged.
2. "Games above .500" is explained by the note under the season charts and by the Glossary.

**Checked**
- All tests pass. The data tests (`-m data`) were not run: no SQL or metric changed.
- In a visible window with the real 2025 data on the dark theme. At 1024 px: the Glossary, the WAR and WPA tooltips (the two longest) on a player card, and Leaders after a visit to Glossary. At 375 px: the Glossary and its section links.

**Not done or not checked**
- The light theme and a real phone.
- The README's Explore screenshot still shows the old tabs. Retake it after Cleanup 2, which changes the same page.

**Next**
1. Cleanup 2: remove the extra team and player pickers, and use dropdowns instead of radio buttons.
2. Cleanup 3 and 4, then M6's private connector trial. Ask the owner before adding the MCP Python SDK.

**Open questions**
- Should the WAR and WPA definitions be shorter? They fit in their tooltips.
- The open questions in the entries below still stand.

### 2026-12-29: A tab for each league, with its chart under its tables
PR 6 is merged (#78), but without the two changes the owner had noted for it: P1 and P2 in `ux-reviews/2026-12-29-thorough/cleanup-notes.md` (gitignored). This builds them.

**Done**
- Inside Standings, League, there are two tabs: American League and National League. Each has only that league's tables, chart and notes. Date ranges have the same two tabs, without charts.
- The wild-card chart is under its league's tables, at the page's full width. The Division charts stay beside their tables.
- Team names have more room, so "Arizona Diamondbacks" is no longer cut off there. On a phone, W and L still show without scrolling.
- If a league has no games in the dates, its tab stays and says so.

**Decisions made (owner)**
1. The chart goes under the tables. This replaces PR 6's chart to the right of them.
2. These two come before Cleanup 1.

**Checked**
- All tests pass. The data tests (`-m data`) were not run: no SQL or metric changed.
- In a visible window with the real 2025 data on the dark theme: both leagues at 1024 px, and the National League at 375 px. The National League chart fills the page's width, though its tab starts hidden. Going from Whole season to Season as of, to Date range and back stays on the National League.

**Not done or not checked**
- "Los Angeles Angels of Anaheim" is still cut off.
- The light theme and a real phone.

**Next**
1. Cleanup 1 in the same notes: remove the "What do these columns mean?" button, shorten the tooltips and make Glossary a main tab. The plan and its questions are with the owner.
2. Cleanup 2 to 4, then M6's private connector trial. Ask the owner before adding the MCP Python SDK.

**Open questions**
- The open questions in the entries below still stand.

### 2026-12-29: UX review PR 6, season charts for the wild-card races
PR 5 is merged (#77). This is the last of the six in `ux-reviews/2026-12-29-thorough/enhancements.md`.

**Done**
- On Standings, League, each league is one row: its tables, and a season chart to the right (under them on a phone). A line and headings separate the leagues.
- On the date viewed, teams holding a wild card have solid lines, the closest teams chasing one have dashed lines, and the rest are grey. A thick dashed line is the last wild-card spot on each date. Division leaders are left out, and a line under the chart names them.
- Pointing at a line gives the team's record, games above .500 and WCGB that day, and who held the last spot.
- `standings_by_date` also returns each day's wild-card race. `metrics.md` has the rule as decision 20.
- Fixed in PR 5's charts too: after a change of theme, labels kept the old theme's color (white on white) until the next click. The chart now picks its text color in the browser.

**Decisions made (owner)**
1. The `context/` wording, approved before building.

**Choices to confirm (owner)**
1. Highlighted: the three closest teams within 5 games, plus any tied with the third (the review's suggestion).
2. The scale fits the race, so teams far behind run off the bottom. With every team in view, the 2025 Rockies (76 under .500) flattened the lines that matter.

**Checked**
- All tests pass, and so do the data tests: on 23 dates from Apr 8 to Sep 28, leaders, wild-card holders, ranks and WCGB equal the standings query's.
- In a visible window with the real 2025 data, at 1024 px: Jul 1, Aug 15 and the whole season on dark, the whole season on light and in greyscale. At 375 px on dark: the whole season.

**Not done or not checked**
- On a real phone, whether a tap opens the box of details.
- The last-spot line has gaps on Mar 18 to 29 and Apr 1 to 3 (AL) and Mar 18 to 26 (NL), when teams tied for division leads held every spot. Not every team had started before Mar 27.
- The wild-card rules are now in two SQL files (`05` and `21`). A data test compares them.

**Next**
1. M6: the private connector trial. Ask the owner before adding the MCP Python SDK.
2. M8: check the Ask intro's pennants and World Series claim before loading a season Lahman doesn't cover yet.

**Open questions**
- The open questions in the entries below still stand.

### 2026-12-29: UX review PR 5, season charts for the division races
PR 4 is merged (#76). This is PR 5 of the six in `ux-reviews/2026-12-29-thorough/enhancements.md`.

**Done**
- On Standings, Division, each division's table has a season chart to its right: a line per team, wins minus losses by day, ending on the date viewed. On a phone the chart is under its table.
- A line separates the divisions, and "American League" and "National League" head their halves.
- Pointing at a date lists the five teams in order, with record, games above .500 and GB. A sentence under each chart says where the race stands.
- A date range, or a date before every team has played 10 games, shows one message and the tables two across, as before.
- New metric `standings_by_date` (`21_standings_by_date.sql`). The glossary has "Games above .500", and `metrics.md` has the rule as decision 19.

**Decisions made (owner)**
1. The `context/` wording, approved before building.
2. The chart sits beside its table. This replaces the review's "Table | Season chart" switch and its two-across charts.
3. Dividing lines and clear spacing between divisions and leagues.

**Found while building**
- Two teams tied on the same record share a label, which can't say which line is whose. Then a small key shows above the chart. The three solid lines also differ in width, so all five can be told apart in black and white.
- Vega-Lite (the chart language Streamlit draws) spreads a list of line widths evenly unless the scale is "ordinal". There is a test.

**Checked**
- All tests pass, and so do the data tests: on Apr 8, Jul 1 and Sep 28, every team's W, L and GB equal the standings query's.
- In a visible window with the real 2025 data: 1024 px on dark and light themes, 375 px on dark, in greyscale, and in a red-green color-blindness simulation (an earlier version, before the widths differed).
- On the real page, run without a browser: Apr 3, 7 and 8, Jul 1 and 15, June, and Jul 14 to 16.

**Not done or not checked**
- On a real phone, whether a tap opens the list of teams. In the emulated phone a tap moved the marker, but the list showed only when the pointer moved.

**Next**
1. PR 6: season charts for the wild-card races, beside the League tables with the same dividing lines. Its wording in `context/` needs the owner's approval first.
2. M6: the private connector trial. Ask the owner before adding the MCP Python SDK.
3. M8: check the Ask intro's pennants and World Series claim before loading a season Lahman doesn't cover yet.

**Open questions**
- The open questions in the entries below still stand.

### 2026-12-29: UX review PR 4, Standings and Explore clarity
PR 3 is merged (#75). This is PR 4 of the six in `ux-reviews/2026-12-29-thorough/enhancements.md`, items 4a to 4g.

**Done**
- For a date range, Standings starts with "Records for Jun 1 to Jun 30, 2025 only, not the season standings." On every view with a date bar, "Back to whole season" sits beside the bar whenever another period is chosen.
- "Open a team's page" is a searchable picker above the standings. It works from the keyboard and keeps the dates.
- Three or more tied division leaders get a correct sentence. The League view says when tied leaders hold all three wild cards. Until every team has played 10 games, Standings says it's early.
- The MLB table is 600 px tall and scrolls inside, so its column names stay in view.
- Standard batting tables on Teams and player cards start with PA, AVG, OBP, SLG, OPS and HR. This changes the Dec 27 box-score order.
- The top five in WAR on Players follow the chosen dates.
- When the dates have no games, all four views show the same one message.

**Decisions made (owner, in the review)**
1. The new batting column order replaces the Dec 27 one. Pitching, Advanced, Statcast and leaderboard tables keep theirs.

**Found while building**
- A note appearing above the tabs sent the League tab back to Division. The note now has a fixed place, with a test.
- Beside the bar, the button squeezed it to half width at 375 px. They are now two columns, which stack on a phone. So the bar no longer fills the page's width, even with no button showing.

**Checked**
- 823 tests pass. The data tests (`-m data`) were not run: no SQL or metric changed.
- In a visible window with the real 2025 data. At 1024 px: April 3, September 28, August's top five against the Leaders ranking, July 14 to 16 on all four views, the MLB table and a team's batting table. At 375 px: August on Standings, the team picker and the date bar.

**Not done or not checked**
- On March 27, 28 and 29 and April 2, 2025, the AL had more extra tied leaders than its three wild cards, so "the others take wild-card spots" isn't strictly true on those dates. The approved wording was kept.

**Next**
1. PR 5 and PR 6: the season charts. Their wording in `context/` needs the owner's approval first.
2. M6: the private connector trial. Ask the owner before adding the MCP Python SDK.
3. M8: check the Ask intro's pennants and World Series claim before loading a season Lahman doesn't cover yet.

**Open questions**
- Should the tie sentence change for dates with more tied leaders than wild cards?
- The open questions in the entries below still stand.

### 2026-12-29: UX review PR 3, a message after Stop
PR 2 is merged (#73, and its screenshot in #74). This is PR 3 of the six in `ux-reviews/2026-12-29-thorough/enhancements.md`.

**Found** (visible browser window, slow fake agent, Streamlit 1.69)
- Stop didn't stop the agent. Streamlit interrupts a script only when it calls Streamlit, and the agent never did, so it ran to its answer, which was then thrown away.
- Clicking another control mid-answer did the same: the question vanished while the agent kept running.
- A question asked while a stopped one was still running shared its history. The saved chat then held a question that wasn't on the page.

**Done**
- An interrupted question stays in the chat with "Stopped before an answer. Nothing was saved.", "Ask again" and "Dismiss". A new question, New chat or opening another chat also removes it. An API failure keeps its own message.
- The agent checks for Stop before each request to Claude (`before_request` in `Agent.ask`), so a stopped question sends no more of them.
- Each question works on a copy of the chat's history, which is kept only when the answer arrives.

**Decisions made (owner)**
1. Stop also ends the agent's remaining requests, which the review's list didn't ask for.
2. The message doesn't mention cost. The tooltip on "Ask again" says it is charged as a new question.

**Checked**
- 804 tests pass. The data tests (`-m data`) were not run: no SQL or metric changed.
- In a visible window at 1024 px and 375 px, with made-up chats and a fake agent: Stop, opening Past chats and going to Explore mid-answer, Ask again (also while the stopped request was still running), Dismiss, and a follow-up afterwards.

**Not done or not checked**
- After Stop the spinner stays until the next click, and only then does the message show. Streamlit can't draw anything more in a stopped run; the review accepts this.
- The request under way when Stop is pressed still finishes and is charged.
- A reload forgets a stopped question.
- No live question was asked, so Stop hasn't been tried with the real agent.

**Next**
1. PR 4: seven small fixes to Standings and Explore.
2. PR 5 and PR 6: the season charts. Their wording in `context/` needs the owner's approval first.
3. M6: the private connector trial. Ask the owner before adding the MCP Python SDK.
4. M8: check the Ask intro's pennants and World Series claim before loading a season Lahman doesn't cover yet.

**Open questions**
- The open questions in the entries below still stand.

### 2026-12-29: UX review PR 2, the Ask page
PR 1 is merged (#72). This is PR 2 of the six in `ux-reviews/2026-12-29-thorough/enhancements.md` (gitignored), items 2a to 2e.

**Done**
- There is no sidebar. "New chat" and "Past chats (5)" are in a row at the top of Ask. Past chats opens a popover (a small panel attached to its button) with the same groups and the newest 20, and "Show older chats" under them.
- Choosing a chat closes the list. Deleting one keeps it open. If a chat's file can't be read, the app says "This chat couldn't be opened." and keeps the current chat.
- Each delete icon stays on its chat's row, and long titles are cut with "…". The tooltip names the chat, and the confirm step says where the chat goes.
- A new question and its spinner appear above the chat box, where the answer will be, and the starter buttons go away at once.
- The Ask intro names the loaded seasons, from the data. Two seasons, or a run with a gap, are listed one by one.
- Explore reopens on the view you left, with its team, player and period.
- The README's Ask screenshot shows the new page. Its grand slams answer was copied from the old screenshot, because that chat is no longer saved; the README's SQL still returns the same numbers.

**Decisions made (owner)**
1. No sidebar. This reverses decision 6 of "Saved chat history in the Ask tab" (2026-12-28).
2. Chats and ratings stay on this computer, out of GitHub, until cloud storage is in place.
3. The list stays open after a delete, and closes if a chat can't be opened, so the message isn't covered.

**Checked**
- 793 tests pass. The data tests (`-m data`) were not run: no SQL or metric changed.
- In a visible browser window at 1024 px and 375 px, with made-up chats and a fake agent: opening, starting and deleting chats, asking a first question and a follow-up, and going between Ask and Explore ten times without the tabs moving.
- After a follow-up in a chat two answers long, the page stays where it was. It doesn't jump to the top, and it doesn't follow a long answer down.

**Not done or not checked**
- No live question was asked.
- The delete icons still share one screen-reader name, because Streamlit has no setting for it. The chat's title is only in the tooltip.
- The open chat's title sits slightly to the right of the others, because its highlight is a box with padding.
- At 375 x 812 the chat box is on the first screen, but it can wrap to a taller box that runs about 12 px past the bottom. A smaller phone screen would need a shorter intro or fewer starter questions.
- Clicking another control while an answer is loading, "Past chats" included, stops that answer. PR 3 adds the message for it.

**Next**
1. PR 3: a clear message after Stop.
2. PR 4: seven small fixes to Standings and Explore.
3. PR 5 and PR 6: the season charts. Their wording in `context/` needs the owner's approval first.
4. M6: the private connector trial. Ask the owner before adding the MCP Python SDK.
5. M8: the intro says Ask knows who won the pennants and the World Series. That comes from Lahman, so check it before loading a season Lahman doesn't cover yet.

**Open questions**
- The open questions in the entries below still stand.

### 2026-12-29: UX review done, and PR 1 (ratings for Claude Code)
The rating buttons are merged (#71). The owner ran `/ux-review thorough` and approved a list of enhancements, to be built as six pull requests. The list is in `ux-reviews/2026-12-29-thorough/enhancements.md`, which is gitignored, so open it from the main checkout.

**Done (PR 1)**
- "Was this answer helpful?" shows beside the thumbs, and the line below says which way the answer was rated.
- The reason saves when its box loses focus, so going to Explore or another chat keeps it. "Save reason" still works.
- A reason goes to the chat it was typed in, even when the click that leaves the box also opens another chat.
- If the chat's file can't be written, the app says so and keeps the reason in the box.
- `uv run saber ratings` prints rated answers as Markdown for use in Claude Code: not helpful first, with the reason, earlier questions, steps, SQL and model. It includes deleted chats and only reads. Filters: `--rating`, `--since` and `--limit`.

**Decisions made (owner)**
1. No ratings screen in the app; the command replaces it.
2. A cleared rating keeps its reason in the chat's file, saved as `"rating": null`, and counts as unrated.
3. Changing a thumbs down to a thumbs up also keeps the reason in the file, but `saber ratings` doesn't print it for a helpful answer.
4. `CLAUDE.md` lists the command and says never to commit its output.

**Checked**
- In a visible browser window at 1024 px and phone width, with made-up chats: leaving for Explore and for another chat without saving, clearing and rating again, reloading, and a chat rated before this change.

**Not done or not checked**
- Reloading the page while the cursor is still in the reason box loses what was typed since the box was last left. The browser sends the text only when the box loses focus.
- The save error was tested only with a simulated failure.
- No live question was asked, and the command hasn't been used on real ratings in a new Claude Code session.

**Next** (the build order from the review)
1. PR 2: the Ask page without a sidebar, a new question shown above the chat box, a clearer intro, and Explore remembering its view.
2. PR 3: a clear message after Stop.
3. PR 4: seven small fixes to Standings and Explore.
4. PR 5: the season chart for division races. Its wording in `context/` needs the owner's approval first.
5. PR 6: the season chart for the wild-card races, also with wording to approve.
6. M6: the private connector trial. Ask the owner before adding the MCP Python SDK.

**Open questions**
- The open questions in the entries below still stand.

### 2026-12-29: M6, rating answers
The roadmap is merged (#69).

**Done**
- Each Ask answer has thumbs up and down. A thumbs down is saved at once, then asks for an optional reason. Clicking the chosen thumb again clears the rating.
- Ratings are saved with the answer in the chat's file (`data/chats/`, never committed), as `feedback`: the rating, the time and any reason. Rating an old answer doesn't move its chat up the list.
- Checked in the browser with made-up chats: rating, giving a reason, clearing, reopening a chat, and leaving for Explore and back.

**Not done or not checked**
- There is no list of all ratings yet; they are read from the chat files.
- No live question was asked.

**Next**
1. Owner: run `/ux-review thorough`, with the standings chart and navigation as starting preferences, then approve a list of enhancements to build.
2. M6: build the approved list, including the line chart of the standings over the season.
3. M6: the private connector trial. Ask the owner before adding the MCP Python SDK.

**Open questions**
- The open questions in the entries below still stand.

### 2026-12-29: replan, the next phase
Planning docs only. M5's wrap-up is merged (#68).

**Decisions made (owner)**
1. Milestones M6 to M13, with the data foundation before the new site. Reason: careers, charts and daily updates all depend on it.
2. Replace Streamlit with a website framework chosen in M9, before career pages and charts are built. The aim is a good, simple site, not learning web development.
3. Load 2015 to 2026 locally without waiting for cloud hosting. Lahman's older seasons supply career season totals.
4. Keep FanGraphs' constants and park factors, refreshed on a schedule during a season. Our own are the backup.
5. Keep Savant's CSV export for history, and test MLB's game feed for daily data.
6. Running cost: free first, $5 a month at most. One-time fees are fine.
7. Hard rule 1 lets M7 compare MLB Stats API data with ours. It still supplies no stat.
8. Add a Claude connector (MCP) as an extra way in: a private trial at the end of M6, then a public one in M13. Reason: the person's own Claude plan pays for the model. The website's capped chat stays.

Rejected: keeping the unordered list (no direction); live 2027 first (uncertain start, design not ready); public version first (2025 only, then rework); our own constants now (more upkeep, slightly different numbers); careers and charts in Streamlit (built twice); paid data feeds (cost); signing in with Claude on our site (Anthropic doesn't permit it); asking people for an API key (few have one, and we'd handle their secrets).

**Found**
- All 2025 MLB schedules and box scores are already cached, so daily updates can be rehearsed with few new downloads.
- A quick set of our own wOBA weights came within 0.002 of FanGraphs on average for 461 batters, and 0.007 at most.
- The `/ux-review` skill still says the chat isn't built.

**Not done or not checked**
- MLB's current API terms weren't read, only third-party copies.
- Which Statcast fields the game feed has is unconfirmed.

**Next**
1. M6: rating buttons with a reason, saved with the chat.
2. M6: a line chart of the standings over the season.
3. M6: the private connector trial. Ask the owner before adding the MCP Python SDK.
4. M7: read MLB's current terms, then the 2025 rehearsal.
5. Follow the README's setup steps from a fresh clone.

**Open questions**
- Which fielding source covers 2015 to 2017, before Savant's date filters start? WAR history starts in 2015 (owner, Dec 29, 2026).
- Can Savant and FanGraphs data, or stats built from them, be shown publicly? Deferred by the owner; settle it before M13.
- The connector's data rights, answer quality, hosting and audience (design doc §12.22).
- The open questions in the entries below still stand.

### 2026-12-28: README
Follows the entry below; its branch is merged (#65).

**Done**
- Rewrote `README.md`: what Saber is, a real answer with its SQL, how it works, how answers are checked, setup, limits and credits. Two screenshots are in `docs/images/`.
- The app now shows the source credits at the bottom of every page, as design doc §4 requires. A test checks them there, and the Retrosheet notice in the README.
- The brief now names Sonnet 5.6 as the default model.
- The README says when a question costs more: the first one, or the first after about 5 minutes without one (#67).

**Found**
- `saber fetch` doesn't download the MLB schedule, so a new user's pitches wouldn't match to games. The README says to run `saber backfill`, which also downloads 407 MB of unused box scores.
- `test_an_api_failure_shows_an_error_and_keeps_the_chat` can hit its 30-second limit when the Anthropic library is slow to import the first time. It did once with eight test runs at the same time, took 29.8 seconds in the next run alone, then 4.7. It isn't related to this change.

**Not done or not checked**
- The setup steps haven't been run from a fresh clone.
- The repo has no license file, so others have no stated right to reuse the code.

**Next**
1. A schedule-only download, so setup doesn't need `saber backfill`. Recheck MLB's terms first, and bring the owner the findings before writing code.
2. Follow the README's setup steps from a fresh clone.

**Open questions**
- Add a license, and which one?
- How should the eval catch mistakes in supporting rows, which the judge can't see?
- The open questions in the entries below still stand.

### 2026-12-28: first full run and the owner's grades
The trap results are merged (#63).

**Decisions made (owner, this session)**
1. Set standard readings and minimums for pitch-level questions: `context/metrics.md` decision 18, with "Curveball" and "High fastball" in `glossary.md`.
2. A trap answer must now name the reference's leader. Explaining a difference no longer passes. The traps now mostly test whether the agent follows our rules.
3. This replaces the earlier decision that the agent needs no like-for-like rule (design doc §12.20).
4. Three wording fixes in `agent.md`: keep everyone tied at a list's cutoff, `wild_card_rank` 2 is the second wild card, and a minimum from `metrics.md` is the project's standard.
5. Fix the wording before comparing models, so every model runs on the same `context/`.
6. The Ask tab uses Sonnet 5.6.

**Done**
- Matched the trap reference SQL and checks to decision 18. The leaders are now Walker Buehler (spin), Rafael Devers (curveballs) and Matt Wallner (high fastballs).
- Ran all 18 questions on Sonnet 5.5, three times each: 54 answers for $1.14 of Console money.
- The judge passed all 54, with 94% of style checks met.
- The owner graded 18 answers and agreed with the judge on 15; the target is 16. The owner marked all three traps wrong because their answers differ from the reference. The judge passed them because the checks accept a difference that the stated method explains.
- By the owner's grades, one answer per question, that is 15 of 18 right and 0 of 3 traps, so the trap target (2 of 3) isn't met.
- Reran the traps under decision 18, for $0.32: 9 of 9 right, the same leader in every run, and 94% of style checks met. Every row of the nine tables was recalculated and matches.
- The owner regraded one answer to each trap and marked all three right, as the judge did. With the 15 earlier grades, they agree on 18 of 18, so the judge counts.
- Full run on Sonnet 5.5 with the current `context/`, for $1.14: 54 of 54 answers right, 3 of 3 traps, 94% of style checks met. The answers are about as long and as quick as in the first full run, so the new rules didn't make simple answers hedge.
- The seven worked examples that ended in `limit 10` now keep ties, and a test stops `limit` coming back. Example 10 had been leaving out four teams tied for tenth.
- Ran the golden set on three models with the final `context/`, all three at the same time, for $2.60. The answers were then read, and most supporting numbers recalculated:

  | | Sonnet 5.5 | Sonnet 5.6 | Haiku 5.5 |
  |---|---|---|---|
  | Questions passed (of 18) | 18 | 18 | 18 |
  | Traps passed (of 3) | 3 | 3 | 3 |
  | Answers right (of 54) | 54 | 54 | 51 |
  | Style checks met | 98% | 94% | 90% |
  | Median seconds per answer | 6.6 | 6.6 | 5.1 |
  | Cost of 54 answers | $1.19 | $1.31 | $0.11 |

- The grand slam and wild card mistakes are gone: every grand slam table keeps all four teams tied at six, and no answer calls the Padres the top wild card.
- Checked that the judge rejects wrong answers: under the new checks it failed eight of the nine old trap answers, and passed the one that matches the new reference.
- Read every answer of the full run. Recalculated all rows of the spin and high-fastball tables, and the curveball leaders: they match under the choices each answer states, apart from the counts below.

**Found**
- The leader changed between runs in all three traps, and in none of the other 15 questions. The agent picks its own minimum, and its own meaning of "high fastball", each time.
- "Curveball" wasn't defined in `context/`: the agent counted only `CU`, while our reference also counted knuckle and slow curves.
- The judge sees only the question, the answer and the reference result, so it misses mistakes elsewhere in an answer:
  - Grand slam tables that stop at six rows leave out two of the four teams tied at six: one answer of three in the first full run, two of three in the second. The agent's SQL uses `limit`, and only the Tier 1 tools keep ties.
  - An answer in each full run called the Padres the NL's top wild card; they had the second.
  - Balls in play sometimes included bunts or untracked balls that the average leaves out.
  - One answer called Savant zones 11 and 12 "just above" the strike zone; they also include pitches beside it.
- Mistakes the eval didn't flag in the three-model runs:
  - Sonnet 5.6: one wrong number (33.6 innings for 33.2).
  - Sonnet 5.5: one wrong number (44 hits for 48), a count that differs between an answer's text and its table (387 and 388), two spin answers that blame pitch mix although the method rules it out, and one minimum called "my choice".
  - Haiku 5.5: an invented NL wild card story that names AL teams, wrong teams for Buehler and May in the last 30 days, "well over 300" balls in play for a player with 271, tables ranked out of order, a note about tied teams the table doesn't show, and "ten pitchers qualified" when 367 did.
- Four Sonnet answers give total balls in play beside an average exit velocity that leaves out bunts and untracked balls. The counts differ by up to 5.

- Sonnet 5.6 rejects a follow-up when the prompt changed after an earlier answer, for example after an edit to `context/`. The loop now resends such a chat once without the outdated thinking. The eval asks single questions, so it couldn't have caught this.
- Follow-ups work on the live API ($0.12, four questions, with a shortened prompt): in the same chat, after reopening a saved chat, and after the prompt changed. In the last case the API did reject the first try, and the resend kept the chat's context.

**Not done or not checked**
- Each model ran once on the final `context/`, so small gaps between them could be chance. The times were measured with all three running at once.
- The 18 of 18 combines two runs: 15 grades from the full run and three from the rerun.
- How Savant groups curveballs wasn't checked.
- The supporting WAR, wRC+, wOBA and FIP figures in the answers weren't recalculated separately.

**Next**
1. README.

**Open questions**
- How should the eval catch mistakes in supporting rows, which the judge can't see?
- The open questions in the entries below still stand.

### 2026-12-28: first trap run
The eval runner is merged (#62).

**Decisions made**
1. The agent doesn't need a like-for-like rule (design doc §12.20): it compared each pitch type with itself in all three spin answers without one.

**Done**
- Ran the three traps on Sonnet 5.5, three times each: 9 of 9 answers right and 94% of style checks met, for $0.33 of Console money.
- Read every answer, and recalculated its leader and top rows with separate queries. All matched.

**Found**
- The same question can name a different leader each run, because the agent picks a new minimum or pitch type each time. The spin question gave three leaders and the curveball question two. Each answer was right for the choices it stated.
- The judge can't verify players outside the reference result. It accepts them when the stated minimum explains the difference, so check those numbers separately.

**Next**
1. Full run on Sonnet 5.5: `uv run saber eval --yes` (54 answers, about $2 of Console money, with the owner's OK). Read the answers, not only the scores.
2. Owner grades 18 answers with `uv run saber eval --grade FILE`; the judge counts once it agrees on at least 16.
3. If other answers change between runs too, propose standard minimums for `context/`.
4. Compare Sonnet 5.6 and Haiku 5.5, then write the README.

**Open questions**
- Should `context/` set standard minimums for pitch-level questions, so repeated answers agree?
- The open questions in the entries below still stand, except the like-for-like rule.

### 2026-12-28: the eval runner
The golden questions are merged (#61), with the reworded doubleheader question.

**Done**
- `saber eval` (`src/saber/evals/`): asks each question three times, checks facts in code, has Opus 5.6 grade the rest, and saves each step so a stopped run resumes without paying twice. It sends nothing without `--yes`.
- `saber eval --grade FILE`: the owner grades one answer per question without seeing the judge's grades, then sees how often they agree.
- The judge runs on the owner's Claude plan. Checked with real calls: no API key was used, and the calls counted against the plan's 5-hour limit. The runner removes API keys from the judge's environment and stops if Claude Code reports one, or paid extra usage.
- Tried the judge on four hand-written answers (two trap answers that mislead, one careful one, one career total from memory): it graded each as expected.

**Not done or not checked**
- The agent hasn't been asked any golden question, so no API money has been spent.
- `SABER_JUDGE=api` is tested only with a fake client.
- Fact checks look for names and numbers anywhere in the answer, so a right number beside the wrong name could pass the code; the judge is the second check.

**Next**
1. Owner: review the PR.
2. With the owner's OK, run the traps: `uv run saber eval --kind trap --yes` (9 answers). This settles design doc §12.20.
3. Full run on Sonnet 5.5; the owner grades 18 answers; then compare Sonnet 5.6 and Haiku 5.5.
4. README.

**Open questions**
- Does the agent need the like-for-like rule (design doc §12.20)?
- The open questions in the entries below still stand.

### 2026-12-28: golden questions and reference SQL
The M5 design is merged (#60).

**Done**
- `evals/golden.toml`: the 18 questions, the facts code will check and the yes or no checks for the judge.
- `evals/sql/`: one reference query per question. All run through the agent's SQL guard, and return everyone who ties.
- `tests/test_golden_set.py`: the set is well formed, no question is a worked example, seven references agree with the tested metrics, and the traps still mislead.

**For the owner to decide (in the PR)**
- "Which team had the best record in doubleheaders?" became "Which team won the most games in doubleheaders?". Two teams went 2-0 and others played far more, so "best" had no single fair answer.

**Found**
- Real ties: pitching WAR (Skenes and Skubal, both 6.6), grand slams and three-hit games. The agent has to name both.

**Not done or not checked**
- The agent hasn't been asked any of these questions, and `saber eval` doesn't exist yet.
- A script calling Opus through `claude -p`, billed to the owner's plan, is still untested.

**Next**
1. Owner: review the questions and SQL.
2. Owner: install Claude Code's command line and sign in; then one test judging call.
3. Build `saber eval`, then run the traps first (design doc §12.20).

**Open questions**
- Does the agent need the like-for-like rule (design doc §12.20)?
- The open questions in the entries below still stand.

### 2026-12-28: M5 design (golden set and scoring)
The pitch questions PR is merged (#59). Planning docs only: nothing is built yet.

**Decisions made (owner, this session)**
1. The golden set and scoring in design doc §10: 18 questions, each run three times, with expected answers calculated from reference SQL at run time.
2. Correct means right facts plus the question's must-haves. Style is scored separately.
3. Saber's answers use the Claude API. The judge, Opus 5.6, runs through Claude Code on the owner's Claude plan, so judging doesn't spend Console money.
4. Sonnet 5.6 joins the model comparison.

Rejected from the earlier M5 sketch: a simulated user (the agent now states a reading instead of asking), a comparison with commit 5cb8388 (the stats and tools have changed too much), and a `/run-evals` skill until the runner has proved useful.

**Found**
- All three traps mislead on 2025 data. For spin, the pitcher with the largest drop overall barely changed within each pitch type.

**Not done or not checked**
- The agent hasn't been asked any golden question, and the reference SQL isn't written, so a question may turn out ambiguous.
- No judging call has been made. The `claude` command wasn't found in the session's shell, and Opus 5.6 through it on the owner's plan is unconfirmed.
- API cost is a rough estimate from one saved chat: $1 to $2 for a full Sonnet run.

**Next**
1. Owner: review the PR.
2. Write `evals/golden.toml` and the reference SQL, for the owner's review.
3. Owner: install Claude Code's command line and sign in; then one test judging call.
4. Build `saber eval`, then run the traps first (design doc §12.20).

**Open questions**
- Does the agent need the like-for-like rule (design doc §12.20)?
- The open questions in the entries below still stand.

### 2026-12-28: pitch questions
The replan is merged (#58). The agent now has a whiff rate definition and the list of pitch outcomes.

**Decisions made (owner, this session)**
1. Whiff rate follows Savant's rule: foul tips and missed bunts are misses, and every bunt attempt is a swing. This replaces the proposal's version, which left bunts out.
2. The wording in `context/` (`glossary.md`, `metrics.md` decision 17, `schema.md`, `examples.md` #14) and design doc §5.

**Done**
- Checked the rule against Savant's 2025 leaderboards: it matches all 52 qualified pitchers, 137 of 145 qualified batters (the rest within 0.2 points) and 1,223 of 1,230 pitcher and pitch-type rows.
- The Ask tab offers "Whose slider gets the most swings and misses?" instead of Seattle's record after the All-Star break.
- Data tests: whiff rate for four players equals Savant's, and `schema.md` lists every pitch outcome in the database.

**Not done or not checked**
- No live question was asked in the Ask tab.
- The cause of the few differences from Savant wasn't traced. By pitch type, some rows are up to 2.4 points off for pitchers and 5.7 for batters.
- Until M5, the agent has no rule about comparing like with like: a question about who lost spin or speed may get a misleading answer.

**Next**
1. Owner: review the PR.
2. M5, with the trap questions (design doc §10).

**Open questions**
- Does the agent need the like-for-like rule (design doc §12.20)?
- The open questions in the entries below still stand.

### 2026-12-28: replan, pitch questions and trap questions
**Decisions made (owner)**
1. Make Saber good at pitch-level questions in one small PR, next, before M5. Reason: the owner wants to ask them, but whiff has no definition and the agent isn't told the pitch outcomes.
2. M5's golden set includes three trap questions, where the obvious query runs but misleads. At least 2 of 3 must pass, reported separately. Reason: an 80% target could pass with every trap failed.
3. A rule to compare like with like, and a worked spin example, wait until the agent fails a trap without them (design doc §12.20).

Rejected: keeping the plan as it was; adding the rule before testing; running the traps before the pitch PR; a whiff leaderboard and dashboard column now.

**Found**
- FanGraphs doesn't count foul tips as misses: for 250 pitchers with 500 or more swings, its 2025 contact rates match ours within 0.1 points without foul tips, and are about 2 points off with them. Savant's rule still needs checking, and it decides, because Savant owns tracking stats.

**Not done or not checked**
- Planning docs only. No trap question has been asked in the Ask tab.

**Next**
1. Pitch questions PR: check the whiff definition against Savant for a few 2025 players; then, with the owner's approval of the wording, add whiff rate to `glossary.md` and `metrics.md`, the pitch outcomes to `schema.md` and a slider whiff example to `examples.md`. Add a pitch question to the Ask tab's starters, and data tests for the outcomes list and whiff rate.
2. M5, with the trap questions.

**Open questions**
- Does Savant count foul tips as misses?
- Does the agent need the like-for-like rule (design doc §12.20)?
- The open questions in the entries below still stand.

### 2026-12-28: our own WAR, PR 4 (batters and totals)
The date fix is merged (#56). The app and the agent now show only Saber's WAR.

**Decisions made (owner, this session)**
1. The `context/` wording for WAR (agent, examples, glossary, metrics, schema).
2. Remove the two `analytics` tables that held only FanGraphs' WAR.

**Done**
- `batter_war` and `war` (batting plus pitching) replace FanGraphs' in the four advanced metrics, for seasons, dates, leagues and teams, with no minimum.
- Dashboard: Leaders has Total WAR and Batting WAR over dates and by league; traded players have WAR for each team; a card leads with the WAR of the side shown, and a two-way player's also shows Total WAR.
- Removed `fct_advanced_batting_season` and `fct_advanced_pitching_season`, which held only FanGraphs' WAR and which the agent could read. A rebuild drops them from older databases. FanGraphs' values stay in `staging` for checks.
- 2025: seasons and full-season date ranges agree for every player. Total WAR is 0.05 wins off FanGraphs on average and 0.57 at most.

**Not done or not checked**
- The live agent was asked three WAR questions, once each, and its numbers matched the database. `agent.md` now has it give our WAR in the same answer when asked for another site's (owner approved).

**Next**
1. Owner: review the PR.
2. M5.

### 2026-12-28: suspended games' plays count on the day the game started
PR 3 is merged (#55). Retrosheet's play file dates each play by the day it happened; its other files date the game.

**Done**
- `staging.retrosheet_plays` takes the game's date, so `fct_plays`, `fct_play_wpa` and `fct_runner_advances` agree with every other table. It affected 201 plays in four 2025 games.
- Only date ranges that split one of those games change: 26 players for May 1 to 19, for example. Full-season numbers don't.
- Tests: one with made-up plays, and one that every game table uses the game's start date.

**Next**
1. Switch batters and total WAR (`war`) to ours in the metrics, dashboard and agent.
2. M5.

### 2026-12-28: our own WAR, PR 3 (fielding)
PR 2 is merged (#54). Batting WAR now includes fielding and framing. The app still shows FanGraphs' WAR for batters.

**Decisions made (owner, this session)**
1. Download Savant's fielding by day and position, and its baserunning once per season.
2. Extra bases: our own by game, brought to Savant's season total with an equal amount per game.
3. Fielding by FanGraphs' method, each position averaging zero. Our own framing at full strength.
4. Then switch batters and totals to our WAR and hide FanGraphs' everywhere, in the next PR.
5. Enhancement to pursue: a sturdier, repeating way to get Savant's data and FanGraphs' constants and park factors, for past seasons and from 2027 for a season in progress (design doc §12.19).
6. The `context/schema.md` wording for fielding and batting WAR.

**Done**
- `saber fetch --source savant_fielding`: 195 daily files and one for the season's baserunning, about 6 MB. It refuses a day unless all eight positions have the same outs, and a baserunning file with only the qualified runners.
- New table `fct_fielding_runs_game`. `fct_batter_war_game` gains `fielding_runs` and `framing_runs`, and its extra bases match Savant's season.
- 2025 against FanGraphs' full WAR, batters with 100 PA: 0.050 wins off on average and 0.53 at most (it was 0.39 and 2.48 without fielding).
- Savant's days add up to its season, and every fielder's outs match Retrosheet by day and position.

**Not done or not checked**
- Catchers are the least accurate, because FanGraphs has its own framing model.
- Batting WAR over a date range has nothing to be compared with.
- Found, not fixed: `fct_plays.game_date` is the day a play happened, so in 2025's four suspended games (201 plays) it breaks our rule that a game counts on the day it started. Date ranges that split one of those games are slightly off in the calculated stats and WPA.

**Next**
1. Owner: review the PR.
2. Fix the date of suspended games' plays in `fct_plays`.
3. Switch batters and total WAR (`war`) to ours in the metrics, dashboard and agent.
4. M5.

**Open questions**
- How to get data on a recurring basis (design doc §12.19)?
- Fielding for 2015 to 2017, before Savant's date filters start.

### 2026-12-28: our own WAR, PR 2 (show pitching WAR)
PR 1 is merged (#53). Pitchers now show Saber's WAR instead of FanGraphs'.

**Decisions made (owner, this session)**
1. Switch pitching now; batters and totals keep `fwar` until our batting WAR has fielding.
2. The WAR wording in `context/` (`agent.md`, `glossary.md`, `metrics.md`, `schema.md`).

**Done**
- `pitcher_war` replaces `pitching_fwar` in the four advanced metrics, for seasons, dates, AL or NL, and each team of a traded player. No minimum.
- Dashboard: "WAR" on pitching leaderboards, team tables and player cards. A two-way player's card also shows his total fWAR.
- Total fWAR is no longer offered under Pitching leaders; it stays under Batting.
- Agent tools take `pitcher_war` for any dates and league.
- 2025: every pitcher's season value equals the same dates' value.

**Not done or not checked**
- No live question was asked in the Ask tab.
- The total fWAR leaderboard still ranks pitchers by FanGraphs' number, so it can differ slightly from their WAR.

**Next**
1. Owner: review the PR.
2. Fielding from Savant, then switch batters and totals.
3. M5.

### 2026-12-28: our own WAR, PR 1 (pitching and batting tables)
Pitching and batting WAR by game, from data we already had. Batting has no fielding yet.

**Decisions made (owner, this session)**
1. Build pitching and batting WAR now and add fielding later, so new data doesn't hold up finished work.
2. No new Savant data until fielding is taken up.
3. The `context/schema.md` wording for the new tables, which tells the agent not to answer from them yet.

**Done**
- New tables: `fct_pitcher_war_game`, `fct_batter_war_game`, and their inputs `leverage_index`, `fct_framing_game` and `fct_runner_advances`.
- FanGraphs' FIP park factor, runs per win and steal values now load, from the files already cached. An older database gets the new columns by itself; run `uv run saber load --source fangraphs` once to fill them.
- 2025 against FanGraphs: pitchers 0.024 wins off on average and 0.20 at most. Batters, with FanGraphs' fielding taken out, 0.08 and 0.70.
- Checks for both in the data tests (design doc check 9).

**Not done or not checked**
- Nothing in the dashboard, metrics or agent uses the new tables; they still show FanGraphs' WAR.
- `batter_war` differs from FanGraphs' full WAR by 0.39 on average and 2.48 at most, because fielding is missing.
- One season only, with three settings chosen on it.

**Next**
1. Owner: decide whether to show our WAR before fielding is added (recommended: pitching now, batting and total once fielding is in).
2. Switch the metrics, dashboard and agent from fWAR to our WAR.
3. Fielding from Savant.
4. M5.

**Open questions**
- How to get fielding for 2015 to 2017, before Savant's date filters start?
- Should Statcast tables show PA and IP in the same place as Standard and Advanced? (Carried over.)

### 2026-12-28: WAR study (research only)
Rebuilt 2025 WAR part by part and compared it with FanGraphs'. Full results in `docs/WAR_STUDY.md`. No code, tables or context changed.

**Decisions made (owner, this session)**
1. Saber calculates pitching WAR and batting WAR, and total WAR is their sum. FanGraphs' WAR is a check in tests and is never shown.
2. Pitcher WAR is stored per game, so any dates add up. It uses the season's leverage and runs per win.
3. Our stats get their own names, such as `pitcher_war`; `fwar` still means FanGraphs' number.
4. Pitcher test limits against FanGraphs: 0.04 wins on average and 0.30 at most.
5. Popups count within 130 feet and framing is pulled toward average for catchers with few pitches. Recheck both when older seasons load.
6. No leaderboard minimum for WAR.

**Found**
- Pitchers: 0.024 wins off on average and 0.20 at most (20+ IP).
- Batters: 0.05 on average and 0.56 at most (100+ PA), using Savant's fielding and baserunning runs. Catcher framing causes the largest misses.
- Fielding must be recentred by position; that was the main cause of the fielding gap.

**Not done or not checked**
- One season only, with a few settings chosen on that same season.
- Our WAR for date ranges was not compared with FanGraphs'.

**Next**
1. Settle the last batting WAR decisions, then build pitching and batting WAR.
2. M5.
3. Discuss splits as a feature.

**Open questions**
- How to get fielding for 2015 to 2017, before Savant's date filters start?
- Should Statcast tables show PA and IP in the same place as Standard and Advanced? (Carried over.)

### 2026-12-28: calculated advanced stats, PR 2 (WPA)
WPA for batters, runners and pitchers, for seasons and date ranges, from our own win-expectancy table.

**Decisions made (owner, this session)**
1. `analytics.win_expectancy` has one set of chances per home park. A read-only test on 2025 suggested FanGraphs adjusts for the park: doing so cut the worst miss from 1.01 wins to 0.59 for batters and from 0.87 to 0.57 for pitchers.
2. Credit goes to the batter on a plate appearance, otherwise to the runner; the pitcher gets the opposite.
3. WPA is stored by play in `analytics.fct_play_wpa`, because it adds up.
4. Limits against FanGraphs (design doc check 8): 0.10 wins on average and 0.75 at most for batters, 0.07 and 0.70 for pitchers. This settles §12.18.
5. The context wording: the WPA glossary entry, `metrics.md` decision 14, the two tables in `schema.md`, and WPA in `agent.md`'s stat list.

Rejected: a home advantage (the match got slightly worse), and tuning the Athletics' park factor, which causes many of the largest misses left.

**Done**
- The two tables, built in SQL in about 2.5 seconds. Staging's plays gained `acting_runner_id`.
- `wpa` and `pitcher_wpa` in the four advanced metrics, the dashboard's Advanced tables and the agent's tools. Leaderboards have no minimum.
- 2025 against FanGraphs: 0.08 wins off on average and 0.59 at most for batters, 0.05 and 0.57 for pitchers. Every game adds up to half a win. Leaders: Ohtani 5.72, Skenes 5.15.

**Not done or not checked**
- No live question was asked in the Ask tab.
- The limits rest on one season; look again when older seasons are loaded.

**Next**
1. WAR study (design doc §12.17).
2. M5.
3. Discuss splits as a feature.

**Open questions**
- Can we calculate WAR closely enough (design doc §12.17)?
- Should Statcast tables show PA and IP in the same place as Standard and Advanced? (Carried over.)

### 2026-12-28: calculated advanced stats, PR 1
wOBA, wRC+, FIP, ISO, BABIP, BB%, K% and BB/K now come from Retrosheet's plays, for seasons and date ranges alike. FanGraphs supplies the yearly constants and park factors, and its published values check ours.

**Decisions made (owner, this session)**
1. Everything is calculated from `fct_plays`, which matches the 2025 game lines exactly for every count used.
2. The baseline is always the whole league's season: constants are never recalculated for a date range or split.
3. No wRC+ for home or road games alone, because the park factor is already halved; offer wOBA. Date ranges keep the halved factor.
4. No split tools or dashboard controls yet; one tested example query gives the agent wOBA by pitcher hand.
5. Pitchers get FIP, BABIP, BB% and K%; ISO and BB/K are for batters only. FIP works in splits, ERA doesn't. Splits show PA or innings and have no minimum.
6. New table `analytics.league_baselines`, beside `season_constants` and `park_factors`.
7. The context wording for all of this (`metrics.md` decision 13, glossary entries, agent rules, examples 2 and 13, the new tables in `schema.md`).
8. PA and IP come before the rates on Advanced tables, in the same place as on Standard ones. This replaces the earlier layout, which had them only on leaderboards, at the end.

**Done**
- `saber fetch` and `load` handle FanGraphs' constants and park factors (its Guts page moved to `/tools/guts`).
- wRC+ is worked out for each team a player batted for, then averaged by PA. That cut the largest gap to FanGraphs from 1.10 to 0.17 (batters with 100+ PA).
- FIP's formula corrected in `metrics.md`: intentional walks count. Subtracting them missed by up to 0.45.
- Metrics by season and by dates, for MLB, AL or NL and by team. fWAR stays season-only and MLB-wide, and by team it shows only for players with one team.
- Dashboard: Advanced works on Leaders, Teams and Players for every period; captions credit only the counts a table shows.
- Agent tools offer the same stats and refuse only fWAR by date or league.
- Tests: 861 pass (662 unit, 199 data), including design doc check 8. Leaders, Teams and a player card checked in the browser.

**Not done or not checked**
- Only one live question was asked in the Ask tab (owner's OK): "Who had the best wRC+ in July?". The answer matched the metric (Nick Kurtz, 276 in 101 PA) and named the source, minimum and season baseline. The home/road wRC+ refusal and wOBA by pitcher hand haven't been tried live.
- The "excellent" benchmarks in the new glossary entries are rules of thumb, not computed.

**Next**
1. PR 2: the win-expectancy table and WPA.
2. WAR study (design doc §12.17).
3. M5.
4. Discuss splits as a feature: what to offer, and where it fits in this order.

**Open questions**
- Can we calculate WAR closely enough (design doc §12.17)? How close should WPA get (§12.18)?
- Should Statcast tables show PA and IP in the same place as Standard and Advanced? They show pitches and balls in play today, with PA or IP last on leaderboards.

### 2026-12-28: replan, calculated advanced stats before M5
**Decisions made (owner)**
1. Saber calculates wOBA, wRC+ and FIP from Retrosheet with FanGraphs' formulas, the same way for full seasons and date ranges. FanGraphs' published values become the check. Reason: advanced stats were the only ones that couldn't be viewed over dates.
2. Add ISO, BABIP, BB%, K%, BB/K and WPA to the advanced stats, calculated the same way.
3. WAR stays FanGraphs' season value for now. Once the other stats are proven, study why our WAR differs and refine it before deciding whether to build it.
4. All of this comes before M5.

Rejected: keeping advanced stats season-only; building WAR now; waiting until after M5; published values for seasons with ours for dates; fetching FanGraphs' own date ranges (about 16 requests per range); Savant's win-expectancy column for WPA (no closer to FanGraphs, and a second source).

**Done**
- Research and planning docs only. Throwaway scripts compared the formulas with FanGraphs for 2025 (100+ PA or 20+ IP):
  - Largest gaps: wOBA 0.0002, wRC+ 1.2, FIP 0.00; ISO, BABIP, BB%, K% and BB/K under 0.001.
  - wOBA, wRC+ and FIP for July 2025 were as close, checked on FanGraphs' top 100 batters and pitchers by WAR only.
  - WPA from our own win-expectancy table: 0.12 wins off on average and 0.98 at most for batters, 0.09 and 0.85 for pitchers. Crediting steals and other running plays to the runner nearly halved the batters' average gap.
- The brief's non-goal "our own run-expectancy models" is gone, because WPA needs one.

**Next**
1. PR 1: constants, park factors, then wOBA, wRC+, FIP, ISO, BABIP, BB%, K% and BB/K for seasons and dates, with tests, dashboard, agent and context.
2. PR 2: the win-expectancy table and WPA.
3. WAR study (design doc §12.17): find the causes of the largest pitching misses, and which batting parts Retrosheet or Statcast can supply.
4. M5.
5. Discuss splits (such as against left-handers, or home and away): what to offer, and where it fits in this order.

**Open questions**
- Can we calculate WAR closely enough (design doc §12.17)? How close should WPA get (§12.18)?
- Which of the new stats should pitchers get? BB%, K%, BABIP and WPA apply to both sides.
- The other open questions in the entries below still stand, except wRC+ and wOBA over dates, which is decided.

### 2026-12-28: Saved chat history in the Ask tab
The owner asked to be able to return to older chats. Discovery first: the owner took all nine recommendations.

**Decisions made (owner, this session)**
1. One JSON file per chat in `data/chats/` (gitignored, follows `SABER_DATA_DIR`), named by time plus a short random id.
2. Each file keeps the title, created and updated times, each turn's question, reply, steps, SQL, token use and model, and the API history, so a reopened chat takes follow-ups and M5 can reuse past questions.
3. Title: the first question, cut at a word to about 60 characters. No AI-made titles.
4. Delete only, with a confirm step; it moves the file to `data/chats/deleted/`. No rename.
5. The newest 20 under Today, Yesterday and Earlier, with "Show older chats" for the rest.
6. The sidebar shows on Ask only. (Reversed on 2026-12-29: there is no sidebar; chats are listed inside Ask.)
7. Saved after each answer; failed questions aren't saved; an empty chat isn't saved.
8. "New chat" in the sidebar replaces the "New conversation" button.
9. Checked with two live questions (owner's OK).

**Done**
- `src/saber/app/history.py`: save, load, list, delete, titles, date groups and JSON for the SDK's message blocks (`model_dump`). It writes a temporary file and then renames it, so a crash can't leave a half-written chat.
- `dashboard.py`: `chat_sidebar` and `chat_entry` in `st.sidebar`, drawn only while Ask is open; New chat, open and delete use button callbacks.
- Tests: `tests/test_history.py` and six new Ask-tab tests with the fake agent; tests save chats under `tmp_path`. 629 tests pass (data tests not run in this worktree, which has no database).
- Browser check on the 2025 data: asked "Who led the AL in home runs?", reloaded the page, reopened the chat from the sidebar, asked "And who was second in the NL?" and got Ohtani (55, behind Schwarber's 56), so the reopened history worked. Then deleted it. Explore has no sidebar.

**Not done or not checked**
- The delete icon has a tooltip but no screen-reader name (Streamlit icon buttons).

**Rule reworded (owner)**
- CLAUDE.md hard rule 1 and design doc §"No hardcoded today": the clock never chooses data. `history.now()` is the one clock read, for chat timestamps only.

### 2026-12-28: M4 tuning pass from hands-on use
The owner used the Ask tab live (worst hitter by fWAR, home runs hit against allowed and their link to winning, best 10-game stretch, a good hitter's worst slump) and approved five edits.

**Decisions made (owner, this session)**
1. Undefined words ("slump", "generally good") and "best" or "worst" with no stat: the agent picks a stated reading and answers, offering one other reading in a line, instead of asking first. Default "best/worst" is fWAR for a full season, OPS over dates.
2. `context/agent.md` and `context/examples.md` are approved (no longer drafts).

**Done**
- `agent.md`: scope in the first sentence (UX finding #15); say who a minimum leaves out; the stated-reading rule above.
- `examples.md`: #12 best N-game stretch (rolling window, 3.1 PA per game) and #13 a slump by a good hitter (FanGraphs wRC+ with a Retrosheet 15-game OPS). Both run through the SQL guard; #12 reproduces the live answer (Nick Kurtz, Jul 13 to 26, 2.012 OPS).
- Tool schemas: `season` says to give a season or dates, never both (the `player_lines` refusal from the live check), with a regression test.
- 618 tests pass, plus 151 data tests.

**Not done or not checked**
- No live question was rerun after the edits; M5's golden set will compare before (commit 5cb8388) and after.

**Next**
1. M5: golden set with reference SQL (not stored numbers), code checks plus an AI judge on the `agent.md` rubric, a simulated user for clarifying questions, and a `/run-evals` skill that traces failures and proposes context edits. Needs design-doc changes approved first. Sonnet against Haiku; README.
2. Owner approves standings wording for W and L in `context/glossary.md` (finding #10).

**Open questions**
- wRC+ and wOBA over dates: compute them from Retrosheet plays with FanGraphs' season constants? That changes "FanGraphs owns advanced stats" (design doc §4); owner's call, later.
- Should `context/metrics.md` describe `team_qualifiers`? (Carried over.)
- Ask opens first. Keep it? (Carried over.)

### 2026-12-27: UX review build: drill paths, periods, layout (PRs #44, #45, #46)
Built the three PRs of `ux-reviews/2026-12-27-thorough/build-plan.md` (gitignored), stacked, each checked in the browser on the 2025 data. The owner merged all three; #46 was squash-merged.

**Decisions made (owner, this session)**
1. First half / Second half split at the All-Star break found in the schedule: the longest July gap in the loaded games (`metrics.all_star_break`; 2025 gives Jul 13 / Jul 18). The data doesn't mark the break.
2. The Teams qualifier comes from a new metric, `sql/metrics/18_team_qualifiers.sql` (`metrics.team_qualifiers`), so the 3.1 PA / 1 IP rule stays in SQL.

**Done**
- #44 drill paths: standings rows open the team on Teams; Teams starts empty instead of on Arizona; honest "Tick the box" captions; an "Open a player's card" picker under Leaders and Teams tables; ticks clear after a drill and tables are keyed by what they show; the card has "Back to ..." and a team-page button per team.
- #45 periods and qualifiers: a Quick period box (months, halves, last 7/14/30 days from the last loaded game); the leaderboard minimum is a number above the table; a "Qualified only: 81+ PA" toggle on Teams (off by default); a line under the date boxes on typing and the allowed dates; team tiles say "(period)" over a date range; the "jun" case fixed.
- #46 layout and chat: Ask and Explore top tabs (Ask first), Explore views in a segmented control, the period bar folded and named; a site line with "Data through"; "What do these columns mean?" under each table, listing the shown columns; narrow side-by-side standings that show GB, and League split into leaders, wild cards and the chase; Leaders keeps its controls for Advanced over dates; Players empty state with the top five in fWAR; Glossary section links; chat starters, a can't-do line, the question shown at once, a named spinner, and plain steps with technical details behind a toggle. The launcher skill knows the new tabs.
- 617 tests pass, plus 151 data tests.

**Not done or not checked**
- No live chat question in the browser (API spend needs the owner's OK); the chat changes are tested with the fake agent.
- #3's header sort (a re-sort keeps old ranks): Streamlit 1.69 can't turn header sorting off.
- `context/metrics.md` doesn't describe `team_qualifiers` (context changes need approval; the agent doesn't use it).
- Plan's "Not today": standings wording for W and L in the glossary, theme contrast, #15 for the agent tuning pass, #18 (and the Skubal row in batters' fWAR), Website-later items.

**Next**
1. Owner uses the new layout and the Ask tab, including a live question to see the question echo and spinner.
2. Owner approves standings wording for W and L in `context/glossary.md` (finding #10).
3. The M4 tuning pass on `context/agent.md`, `examples.md` and the tools (adds #15), then M5.

**Open questions**
- Should `context/metrics.md` describe `team_qualifiers`? (Context change; needs approval.)
- Ask now opens first. Keep it, or open on Explore until the chat is tuned?

### 2026-12-28: M4 live check and dashboard launcher skill
**Done**
- #40, #41 and #42 merged. The owner added an API key to `.env` (with a Console spend limit).
- Live check, 4 questions through the agent, all answered correctly, $0.13 in total, 2 to 6 seconds each. AL home run leader (`leaders`), Cal Raleigh in July (`find_player`, `player_lines` by dates), most one-run wins (its own `run_sql`) and a World Series prediction (declined, offered what it can look up). The first question paid about $0.08 to cache the system prompt (~33,000 tokens); later ones read it from the cache, about 1 to 2 cents each.
- `/open-project-saber-dashboard` skill: starts the dashboard from `.claude/launch.json` (headless, so Streamlit's first-run email prompt never blocks it), or reuses one already on port 8501, and opens it in the Claude app's browser pane; optional tab name or `restart`.
- Bug fix with regression test: the no-key Ask tab test failed once `.env` had a key, because `get_settings()` calls `load_dotenv()` and put the key back. The test now stops `.env` from loading.

**Tuning list (for the pass after the owner uses it)**
- `player_lines`: the agent first sent a season and dates together, which the tool refuses; it recovered on the next call. Say in the tool description to give dates without the season.

**Next**
1. Owner uses the Ask tab and notes what surprises them.
2. Tuning pass on `context/agent.md`, `examples.md` and the tool descriptions from those notes and the list above; mark the drafts approved when the owner is happy.
3. M5: the golden set, Sonnet against Haiku, and the README.

### 2026-12-27: M4 plan and context library (PR 1 of 3)
**Decisions made (owner approved the plan as recommended)**
1. Add the `anthropic` Python SDK.
2. Our own small agent loop instead of the SDK's beta tool runner, so every SQL statement is recorded and tool calls are capped (about 8 per question). Design doc §9 and the brief updated.
3. Claude Sonnet 5.5 at low effort, with the API's refusal fallback on; Haiku 5.5 compared in M5.
4. Seven Tier 1 tools over the 17 metrics, including a new `find_player` (name to Retrosheet IDs).
5. `run_sql` guard: separate read-only connection with external access off and configuration locked (closes the `.env` hole from M2's open questions), one `SELECT` on `analytics.*` checked by DuckDB's parser, 200 rows, about 10 seconds.
6. Context library: `schema.md`, `examples.md` and `agent.md`; prompt order `agent.md`, glossary, metrics, schema, examples, cached.
7. The chat is an Ask tab in the dashboard, with the SQL in an expandable section.
8. Memory for the browser session only.
9. Cost caps per question plus a Console spend limit; key in `.env`.
10. Fake-client unit tests, guard tests, and a few real questions run by hand with the owner's OK.
11. Three PRs: context library; SQL guard and tools; loop and Ask tab.

**Done**
- Drafts for review: `context/schema.md` (all 19 analytics tables, every column, join rules, which table answers what), `context/examples.md` (11 question → SQL pairs, each checked on 2025) and `context/agent.md` (instructions). `context/README.md` lists every file and its status.
- `tests/test_context.py`: schema.md documents exactly the `sql/analytics` models; every database column appears in its table's section (data test); every example is one `select` on `analytics` and runs with rows (data test).

- PR 2 (branch `m4-agent-tools`, stacked on PR 1), no new dependency:
  - `src/saber/agent/sql_guard.py`: `connect_readonly` (read-only, external access off, extension autoload off, 2 GB memory limit, configuration locked) and `run_sql`. It checks one SELECT with DuckDB's parser, walks the parsed query so every table is `analytics.<table>` or the query's own CTE, refuses table functions and DESCRIBE, SHOW and SUMMARIZE, returns at most 200 rows and stops after 10 seconds.
  - `src/saber/agent/tools.py`: `seasons`, `find_player` (case and accent blind; lists every match), `standings`, `leaders`, `player_lines`, `team_lines`, `player_roles` and `run_sql`, as API tool definitions plus `call_tool`. Each opens its own locked connection; a bad argument gets a message the agent can act on (FanGraphs over dates, an unloaded season, a wrong stat).
  - Tests: `tests/test_sql_guard.py` (81, every way around the guard we found), `tests/test_agent_tools.py` (52) and a data test that every `examples.md` query passes the guard. 568 tests pass, plus the data tests.

**Notes**
- DuckDB parses DESCRIBE, SHOW and SUMMARIZE as SELECTs. `SUMMARIZE raw.<table>` would have shown values from a raw table, and `SHOW TABLES` names tables outside analytics, so the guard refuses them by name; a test covers each.
- `find_player` first matched with LIKE, so `%` acted as a wildcard; it now matches plain text.
- PR 2 is stacked on PR 1. Merge PR 1 with a merge commit (not squash), or PR 2 needs `main` merged in afterwards, as happened with #36.

- PR 3 (branch `m4-agent-loop`, stacked on PR 2): added the `anthropic` SDK (2.25.0).
  - `src/saber/agent/prompt.py`: the system prompt, `agent.md` after its `---` line, then the four reference files whole, each in a `<context_file>` tag. About 70,000 characters, cached.
  - `src/saber/agent/loop.py`: `Agent.ask(question, history)`. Sonnet 5.5 at low effort with the refusal fallback; caches the prompt and the conversation; runs each tool call through `call_tool` and records it (with its SQL) as a `Step`; at 8 tool calls it says so and asks for an answer with tools off; parallel calls past the budget are refused, not run; on an API failure the history is put back. `SABER_AGENT_MODEL` switches the model (`.env.example`).
  - Ask tab in the dashboard (between Players and Glossary): chat history for the browser session, "New conversation", and under each reply a folded "How this was found" list of steps with their arguments, SQL and token use. It warns when no key is set, and API failures show as a plain message.
  - Tests: `tests/test_agent_loop.py` (25, fake client, no API calls) and four Ask tab tests in `tests/test_dashboard.py` with a fake agent. 596 tests pass.
  - Checked in the browser: the tab, the no-key warning and an error reply. Not checked: a real answer, because `.env` has no key yet.

**Notes**
- The owner chose to finish the agent end to end and tune its context after using it, so the three `context/` drafts stay marked draft until then.
- Importing the `anthropic` SDK takes about 5 seconds here, which made the dashboard's first load slow; the loop now imports it only when a question is asked (a test checks).
- Streamlit drew a new reply below the question box; the tab now reruns after each answer so the chat reads top to bottom.

**Next**
1. Owner adds `ANTHROPIC_API_KEY` to `.env` (with a Console spend limit), then a few real questions by hand to check the whole path.
2. Owner uses the Ask tab; a tuning pass on `context/agent.md`, `examples.md` and the tools follows from what they see. Mark the drafts approved when they're happy.
3. Merge #40, then #41, then PR 3, each with a merge commit.
4. M5: the golden set, Sonnet against Haiku, and the README.

### 2026-12-27: dashboard round 3 (before M4)
Merged as three stacked PRs: #36 (bugs, layout and the stale-server fix), #37 (glossary) and #38 (metrics). #36 was squash-merged, so `main` was merged into the other two branches to clear the conflict that left; a merge commit avoids that for stacked PRs. The stale-server fix came from a separate session (owner approved).

**Inputs:** two read-only review sessions, a fan's review (9 bugs, 12 suggestions) and a UX and stats-learning review, plus the owner's points: PA on every tab, column order, a glossary and tooltips, and keeping the glossary tied to the agent's context. The owner approved the combined list as recommended.

**Done**
- Bugs, each with a regression test:
  - Choices survive while their control is hidden (`persist_state="page"`), so the date controls no longer drift from the data and League no longer resets.
  - Only rate stats show a qualifier, and only their own (pitchers' in IP).
  - Captions end their sentences.
  - Empty periods say "No games were played".
  - Top is a 5/10/25/50/100 picker.
  - The fWAR tiles name FanGraphs.
- Layout:
  - Per-table column orders (`views.LAYOUTS`): counts beside their rates, the ranked stat after the names with ▼ or ▲, and box-score order on lines. PA only on Standard and at the end of Advanced and Statcast leaderboards.
  - Player cards stack Standard, Advanced and Statcast under headline tiles; traded players get a row per team plus a total.
  - AL and NL side by side; tied division leads explained; no Div/WC labels for date ranges.
  - Type captions, pinned name columns, a collapsible period bar.
  - Accent-free search; IDs only when name and teams both match.
  - Total fWAR leaderboard.
- Glossary: `context/glossary.md` (approved) is the one home of stat definitions. `saber.glossary` reads it for every column tooltip, the "What do these mean?" popovers and a Glossary tab. `tests/test_glossary.py` fails when a shown column has no entry, an entry is unused, or a formula link points nowhere. CLAUDE.md now says definitions live only there.
- Metrics (decisions 9 to 12, approved):
  - Standings add RS, RA and Diff.
  - Rows carry team codes (`dim_teams.bbref_team_id`).
  - Advanced lines and leaders add IP and ERA (from the season totals) beside FIP.
  - Statcast leaderboards add pitches.
- Page:
  - Team codes in tables and searchable pickers.
  - A Teams summary (record, place, GB, RS, RA, Diff).
  - Clicking a leaderboard or team row opens that player's card.
- Tests: 359 pass, plus 148 data tests. Checked in the browser on 2025: standings, leaders, glossary, tooltips, a traded player's card, row clicks, the team summary and Advanced pitching.

**Notes**
- Typing a whole date into Streamlit's date box in one go still doesn't take; picking from the calendar or typing month, day and year in turn works, and the box says so.
- Team codes are Baseball-Reference's (KCR, SDP, TBR, WSN), not MLB's (KC, SD, TB, WSH). Standings keep full names.
- Stale servers (the type errors the owner saw): a server started before PR #33 kept the old `saber.metrics`. `saber.app.reload` now drops the saber modules and cached results whenever a `.py` file, a metric query or `glossary.md` changes. Restart a running server once after pulling this; after that, code changes need no restart.

**Decisions made (owner)**
- `context/glossary.md` is the single source for the dashboard and the agent, and CLAUDE.md says so.
- Benchmarks in the glossary are rough rules of thumb, labeled as such.
- Metric decisions 9 to 12 (above). Deferred: K% and BB% on Advanced pitching, more Standard columns, league averages and percentiles, bookmarkable URLs.
- Three PRs for this round. Two-way cards still open on pitching.

**Next**
1. M4: the agent reads `context/glossary.md` word for word as part of its instructions, so the dashboard and the agent share one set of definitions (owner's requirement). Add any new term the agent needs to the glossary first, with approval.
2. Later: K% and BB%, league averages and percentiles, bookmarkable URLs.

### 2026-12-27: UX review panel skill
**Done**
- Added `/ux-review quick | thorough | tune`, an on-demand UX review by a panel of expert personas. It is read-only and writes reports to the gitignored `ux-reviews/` folder.
  - `.claude/skills/ux-review/SKILL.md` runs the review; `guard.py` beside it is a PreToolUse hook that allows only reading, the local dashboard and writing `.md` files in `ux-reviews/`.
  - Two subagents in `.claude/agents/`, both on Sonnet and both running the guard: `ux-explorer` uses the dashboard as user personas and writes `evidence.md`; `ux-panelist` reviews that evidence as one expert and returns findings.
  - `.claude/ux-panel/`: the approved guardrails, six panelist profiles (interaction designer, data-viz specialist, baseball analyst, accessibility specialist, content writer, web product strategist), four user personas (casual fan, first-time visitor, fantasy player, stats analyst) and the report template.
  - `.claude/launch.json` has a second entry, `ux-review-dashboard`, on port 8517, so a review doesn't collide with a dashboard already running on 8501.
- Tests: `tests/test_ux_review.py` (69 tests) covers what the guard allows and blocks, its exit codes, that the skill and both subagents load it, and the port and gitignore settings.
- Checked by hand: a subagent can read, screenshot and click the dashboard in the browser pane, and the docs confirm subagents take their own hooks and model.

**Not done**
- No live review yet. New agent types load only in a new session, and the skill runs only when the owner types it, so the first run is `/ux-review quick` in a new session.
- The browser pane can't save screenshots to files, so the evidence is written step notes and page text, not images.

**Decisions made (owner)**
- A panel of six experts, with a conversation designer added at M4; four user personas. Quick uses the casual fan and first-time visitor with the interaction designer (also applying the data-viz and analyst lenses); thorough uses all four personas and all six panelists.
- Personas write their own goals each run: 1 or 2 before seeing the app and 1 or 2 after a quick look. No fixed task list, and no "repeat last run" option for now.
- It reviews with no code knowledge first, then reads only `src/saber/app/` to say where a fix would go.
- Findings come in two groups: Streamlit now, and Website later. Website-later findings describe capabilities, never a framework.
- Thorough mode explores first, then the panelists review the evidence in parallel, with up to six extra looks.
- Chat reviews (from M4) judge the conversation experience only, with at most 3 questions in quick and 10 in thorough. Deep agent evals are a separate feature.
- The owner records verdicts (accept, reject or defer, with a reason) in each report; the next run collects them into `ux-reviews/decisions.md`, and `/ux-review tune` proposes changes to the panel files, which need the owner's approval.
- Runs only when the owner types it. Reports and verdicts are gitignored; the panel's files are committed.

**Next**
1. Run `/ux-review quick` in a new session, record verdicts, and adjust the panel from what it shows.
2. M4: the agent and context library. Add the conversation designer to the panel when the chat exists.

### 2026-12-27: dashboard tweaks
PR #32 (the first dashboard) and PR #33 (these tweaks) are merged. M3 is done.

**Done**
- Metrics (definitions approved as decisions 5 to 8 in `context/metrics.md`):
  - `standings` takes `group_by` (division, league or MLB) and every row carries the wild-card race: division leader, wild-card rank, whether the team holds a spot, wild-card games behind and a `tied` flag. A tied division lead takes one wild-card spot, because one co-leader is really a wild card (2025 AL: Yankees and Blue Jays).
  - `advanced_leaders` ranks `batting_fwar` and `pitching_fwar` too.
  - Statcast lines take `by_team`; Statcast pitcher leaderboards add `innings_pitched`.
  - New `player_roles` metric (MLB's two-way rule; only Ohtani in 2025).
- Dashboard:
  - A period bar above the tabs: season, then Whole season, Season as of or Date range. A date slider and MM/DD/YYYY date boxes stay in sync, and a range is always complete.
  - Tabs: Standings (Division, League with the wild card, MLB), Leaders, Teams and Players. Leaders, Teams and player cards pick Batting or Pitching, then Standard, Advanced or Statcast. Advanced says it's season only when a date period is picked.
  - Player cards: total fWAR above pitching and batting fWAR; two-way players can switch sides, pitching first; anyone else sees their main side, with the other folded under "Also batted" or "Also pitched".
  - From the user review: key stats first, no columns repeating a value (source and qualifying minimums moved into the caption), `.331`-style rates, "-" for leaders, L10 as "7-3", tables sized to their rows, HR and ERA as default stats, each board remembers its stat, a smaller header with the period, wider name columns, and player and team search by substring.
  - Fixed the date-picking bugs: the page no longer stops while half a range is picked, so the tabs and controls keep their state.
- Tests: 9 metric fixture tests, 3 data tests (2025 wild-card ties, Ohtani the only two-way player, Statcast by team adds up) and a rewritten `tests/test_dashboard.py` (37 tests, including the slider sync and a regression test for the date bug). 319 tests and 148 data tests pass. Checked by hand in the browser on 2025.

**Notes**
- A dashboard server started before a change to `metrics.py` keeps the old code (Streamlit reloads only the page's own folder). Restart `saber dashboard` after pulling.

**Not done (owner agreed)**
- Keeping choices in the URL for bookmarks (Streamlit's `bind="query-params"` could do it later).
- Team abbreviations (every metric returns full names; `dim_teams.bbref_team_id` has them).

**Decisions made (owner)**
- Period: Whole season, Season as of (one end date) and Date range, with Streamlit's date slider kept in sync with separate start and end date boxes.
- Standings: Division, League and MLB views. League adds the wild card; ties are shown as ties, with no tiebreakers.
- Leaders and Teams are organized as Batting or Pitching, then Standard, Advanced (FanGraphs) or Statcast, not by source. Batting fWAR under Batting, pitching fWAR under Pitching; player cards show total fWAR above both.
- "Savant" is relabeled "Statcast" in the app (Statcast is MLB's tracking system; Baseball Savant publishes it). Code names stay `savant_*`.
- Player cards follow MLB's two-way rule (20 IP and 20 games with 3+ PA): pitchers see pitching first, only two-way players see both fully, and the other side is folded away.
- A Teams tab between Leaders and Players: pick a team, Batting or Pitching, then a stat type, and see every player who appeared for that team in the period. Traded players' Advanced values cover every team, with a note.
- FanGraphs stays season only: its values are published season totals and can't be cut by date.

**Next (M4)**
1. The agent and context library (design doc, M4). The chat goes in `src/saber/app/` beside the dashboard.
2. Later, if wanted: bookmarkable dashboard URLs and team abbreviations.

### 2026-12-27: dashboard
**Done**
- Added Streamlit (owner approved the dependency). `uv run saber dashboard` opens it at http://localhost:8501 (`--no-browser`, `--port`).
- `src/saber/app/dashboard.py` draws the page; `src/saber/app/views.py` picks which `saber.metrics` function each view calls and how its columns are shown. Nothing in the app writes SQL.
- Sidebar: a loaded season (latest by default, from the new `metrics.loaded_seasons`), then the whole season or a date range inside it (defaults to the season's first and last game). Tabs:
  - Standings by division.
  - Leaders: batting, pitching, FanGraphs and Savant (batters or pitchers allowed), by stat, league and how many. FanGraphs is season only and MLB-wide; picking it with a date range says so.
  - Players: pick a player (by ID; shared names show the ID) to see their batting, pitching, FanGraphs and Savant lines.
- Every table has a caption naming its source (and where PA and outs came from).
- The app opens the database read-only, one short connection per query, so it never blocks `saber load`. Results are cached until the database file changes.
- Tests: `tests/test_dashboard.py`, 20 tests: each leaderboard calls its metric with the choices, FanGraphs refuses dates, standings use the season's dates, players are told apart by ID, column rules, captions, and Streamlit's `AppTest` runs the whole page on a small database file and on a missing one. Checked by hand in the browser on the 2025 data.
- `.claude/launch.json` lets the desktop app's browser pane start the dashboard.

**Decisions made**
- The owner approved the three choices PR #31 flagged by merging it: Savant pitcher leaderboards rank lowest allowed first, Savant leaderboards take a league (counting only that league's pitches), and FanGraphs values are shown and tied at FanGraphs' own precision (fWAR one place, wOBA three, wRC+ whole, FIP two).
- The owner approved Streamlit, as the brief planned. It brings pandas, pyarrow and others into `uv.lock`.
- Team season lines are not in the dashboard; the owner's list was standings, leaderboards and player lines.

**Next**
1. Owner review, then a PR for the dashboard; M3 is done when it merges.
2. M4: the agent and context library. The chat goes in `src/saber/app/` beside the dashboard.

### 2026-12-27: FanGraphs and Savant metrics
**Done**
- Six metric files, `11_` to `16_` in `sql/metrics/`, each with a function in `src/saber/metrics.py`:
  - FanGraphs, season only: `advanced_season_lines` (batting, pitching and total fWAR, wOBA, wRC+, FIP) and `advanced_leaders` for fWAR (no qualifier), wOBA and wRC+ (qualified batters) and FIP (qualified pitchers, lowest first). MLB-wide only.
  - Savant, for seasons and date ranges, for batters or for pitchers allowed (`role`): `savant_season_lines`, `savant_lines_by_dates`, `savant_leaders` and `savant_leaders_by_dates` for xwOBA, average exit velocity and hard-hit rate, by MLB, AL or NL.
- Qualifying uses the same counts as the other rate stats (season totals tables, or Retrosheet game tables for dates), and leaderboards add `counts_source` beside `source`.
- Tests: 11 more fixture tests (two-way fWAR, the qualifiers, FIP ties at two places, sums before dividing, bunts and untracked balls, pitchers allowed, league pitches, date qualifying, bad roles). Data tests check Ohtani (9.4 fWAR = 7.5 + 1.9, .418 wOBA, 172 wRC+, .425 xwOBA, 94.9 mph, 58.7%), Arraez, Judge's 10.0 fWAR, Skenes's 2.36 FIP, that every FanGraphs row has a name and teams, and that season and whole-season date leaderboards agree for every Savant stat, role and league.

**Decisions made (approved when PR #31 was merged)**
- Savant pitcher leaderboards rank lowest allowed first, and Savant leaderboards take a league (counting only that league's pitches), since every pitch has a team. Written into `context/metrics.md`.
- FanGraphs values are shown and tied at FanGraphs' own precision: fWAR one place, wOBA three, wRC+ whole, FIP two.

**Notes**
- Season and whole-season date Savant leaderboards differ by one batter: Addison Barger has 501 PA in Lahman and 502 in Retrosheet (catcher's interference), so he qualifies by dates only. Expected, and the data test allows exactly that case.

**Next (M3)**
1. The small dashboard. Adding Streamlit needs the owner's approval.

### 2026-12-27: source flag, season totals tables and leaderboards
**Done**
- Added `analytics.season_sources`: one row per season with `lahman_complete` and `season_totals_source`. Lahman is complete when it has every team in Retrosheet's season, each with at least as many games, so a missing team or a partial release switches the season to Retrosheet. 2025: complete, 30 teams and 4,860 team games in both.
- Added `fct_batting_season_totals`, `fct_pitching_season_totals` and `fct_team_season_totals`, which hold each season's totals from the source the flag names. Season lines now read them, so no metric chooses a source.
- Added team season lines and four leaderboards: batting and pitching, each for a season and for a date range, by MLB, AL or NL, with qualifying, ties and league-only stats.
- Tests: 29 fixture tests in `tests/test_metrics.py`. The data tests rebuild the totals tables from Retrosheet and match Lahman's on every row (apart from the 88 interference PA), check Raleigh's 60 AL home runs, Skenes's 1.97 ERA and the Athletics' line, and show season and whole-season date leaderboards agree for every stat and league.

**Decisions made**
- The owner asked for one flag per season, never per stat or per table (design doc §7, decision 12).
- The owner approved the three season totals tables (decision 13).
- Season leaderboards take one `$season`; leaders over several seasons are career questions, out of scope while only 2025 is loaded.

**Next (M3)**
1. WAR, FIP, wRC+, xwOBA, average exit velocity and hard-hit rate, with leaderboards that use the same qualifiers.
2. The small dashboard. Adding Streamlit needs the owner's approval.

### 2026-12-27: season lines and standings
**Done**
- Five metric files in `sql/metrics/`: batting and pitching lines for whole seasons and for date ranges, and standings with games behind, last 10 and streak. `src/saber/metrics.py` runs them and returns one dict per row; every row has a `source` column.
- Season lines use Lahman for a season it fully covers (a team row for every team Retrosheet has) and otherwise sum Retrosheet's game lines, chosen per season. Standings always read Retrosheet.
- 15 fixture tests cover the fallback, traded players, rates from summed counts, zero denominators, doubleheaders, ties for the division lead and inclusive dates. 9 data tests check Rafael Devers, Jhoan Duran, the Athletics and the Rays against check 7's Baseball Reference values, and show that every 2025 batter's full-season line from the game tables matches Lahman's apart from the 88 interference PA.
- The docs said metric parameters look like `:start_date`; DuckDB's notation is `$start_date`, so CLAUDE.md, the design doc and `context/metrics.md` now say that.

**Notes**
- Team season lines (team batting and pitching totals) aren't built yet. Do them with the leaderboards, which need team games for qualifying anyway.
- The season-source rule is repeated in the batting and pitching season files. If a third file needs it, consider a small `analytics.season_sources` table (a schema change, so ask first).

**Next (M3)**
1. Batting and pitching leaderboards, for the season and for date ranges, with qualifying, plus team season lines.
2. WAR, FIP, wRC+, xwOBA, average exit velocity and hard-hit rate.
3. The small dashboard. Adding Streamlit needs the owner's approval.

### 2026-12-27: M3 metric definitions
**Done**
- Wrote `context/metrics.md`: general rules, qualifying, standings, season lines, batting and pitching formulas, and the FanGraphs and Savant metrics. The owner approved it.

**Decisions made**
1. **Source priority** (design doc §4, brief version 7, CLAUDE.md rule 1). Lahman comes out months after a season, so Retrosheet fills the gap. Standings always come from Retrosheet. Player and team season totals prefer Lahman and fall back to Retrosheet game totals for a season Lahman doesn't fully cover. The choice is per season, so one answer never mixes sources, and the answer names its source.
2. **Traded players qualify** on the most games played by any of their teams in the period (162 for a full season).
3. **One qualifier for every rate stat**, FanGraphs and Savant included: 3.1 PA or 1 inning per team game.
4. **FanGraphs leaderboards are MLB-wide only**, because FanGraphs combines a traded player's stints.

**Open questions**
- Fielding and `dim_teams` and `dim_players` have no Retrosheet fallback. Loading a season Lahman hasn't released (2026) needs them built from Retrosheet and the Chadwick Register first.

**Next (M3)**
1. Season lines and full standings in `sql/metrics/`, with tests. Season lines need the fallback from the start, even though 2025 always uses Lahman.
2. Batting and pitching leaderboards, for the season and for date ranges.
3. WAR, FIP, wRC+, xwOBA, average exit velocity and hard-hit rate.
4. The small dashboard. Adding Streamlit needs the owner's approval.

### 2026-12-15: check 7 and the size report
**Done**
- Check 7 passes, so all seven validation checks do. Two team records (Athletics, Rays) and three player seasons (Rafael Devers, the Athletics' Max Muncy, Jhoan Duran) match Baseball Reference on every value compared. They are now a test.
- The owner asked for the lookups to be scripted. A one-time script fetched five pages, 4 seconds apart, after checking `robots.txt`. It isn't in the repo.
- Added `saber size`, which measures each source in a temporary database, and wrote `docs/SIZE_REPORT.md`. 2025 is 620 MB of downloads and 320 MB of database.
- Simulated 2015–2025 by copying 2025 into ten made-up seasons: a 3–4 GB database file, and 1.5–3.5 minutes to rebuild the tables.

- Wrote `docs/DOWNLOADS.md`, the download checklist.

**Decisions made**
- The database stays local for the MVP. The owner wants to explore cloud hosting before pulling any history into local storage, and wants a public version eventually (design doc §12.7, §12.15 and §12.16; brief version 6).

**Open questions**
- What can a public version show? MLB's and FanGraphs' terms are stricter than private use, so Savant and FanGraphs data may have to be left out. Settle this as part of the cloud exploration.

**Next**
1. M3, in this order:
   1. Definitions in `context/metrics.md` (formulas and qualifying rules), for the owner to approve.
   2. Season lines and full standings. The basic versions were planned for M2 but `sql/metrics/` is still empty.
   3. Batting and pitching leaderboards, for the season and for date ranges.
   4. WAR, FIP, wRC+, xwOBA, average exit velocity and hard-hit rate.
   5. The small dashboard. Adding Streamlit needs the owner's approval.
2. After the MVP: explore cloud hosting, then add history. Before adding seasons, let `saber load` take several seasons and rebuild once at the end.

### 2026-12-15: load Savant and finish checks 5 and 6
**Done**
- `saber load` now fills `raw.savant_pitches` (46 columns) and builds `analytics.fct_pitches`: 712,528 pitches. Savant is in `source_coverage`, with a new `unmatched_games` column. A full load takes about 32 seconds, and the database is about 340 MB.
- Checks 5 and 6 pass: every game and player matches. Plate appearances, home runs, strikeouts and walks match Retrosheet for every batter and pitcher in every game, once the scoring rules for replaced players are applied (design doc §5).
- Compared our formulas with Savant's leaderboards for every 2025 batter and pitcher. xwOBA matches for all of them, average exit velocity matches to rounding, and hard-hit rate matches for all but 29 of 1,537. Two batters are now a test.
- `staging.plate_appearance_crosswalk` links the last pitch of every plate appearance to its Retrosheet play. Added because average exit velocity needs Retrosheet's bunt flag.

**Decisions made**
- The owner approved loading 46 of Savant's 119 columns (design doc §7, decision 11).
- The leaderboard comparison changed the metric definitions in the crosswalk entry below: xwOBA leaves out catcher's interference, average exit velocity leaves out bunts, and hard-hit rate divides by all balls in play, not only tracked ones.
- The 12 contradictory pitches need no special case. Eleven are catcher's interference, which isn't a ball in play, and the other has no exit velocity.

**Notes**
- Notes on cloud options and a possible public version (design doc §12.15 and §12.16) are in their own PR, #26. Nothing in them is decided.

**Next (M2)**
1. Check 7: five hand lookups on Baseball Reference.
2. The size report, then `docs/DOWNLOADS.md`.
3. M3: turn the Savant formulas into metric files.

### 2026-12-15: fetch Savant pitches
**Done**
- `saber fetch` now also downloads Savant's pitches, five days per file. All of 2025 is cached: 712,528 pitches in 39 files, 466 MB, about 15 minutes. Nothing is loaded into the database yet.
- Checked the files against the database: all 2,430 games match the crosswalk, every batter and pitcher is in `dim_players`, and home runs (5,650) and plate appearances (182,926) match Retrosheet in every game. This was a one-time check; checks 5 and 6 make it a test once the pitches are loaded.

**Notes**
- Fouls do have a `launch_speed`, so the exit velocity metrics must leave them out (design doc §5).
- Savant fills in its expected wOBA column for walks, strikeouts and hit by pitch with the actual value. Intentional walks have no `woba_denom`, and sacrifice bunts have 0. Seen in one day's file; confirm on the season.
- 11 pitches are described as `hit_into_play` but have `type = 'S'`, and one `swinging_strike` has `type = 'X'`. 446 balls in play have no `launch_speed`. Decide how to treat the 12 when loading.
- The fetch knows only 2025's dates (`config.py`), so it refuses other seasons.

**Next (M2)**
1. Load Savant: choose the columns for `raw.savant_pitches`, build `fct_pitches`, add Savant to `source_coverage`, and finish checks 5 and 6.
2. Compare xwOBA, exit velocity and hard-hit rate for a few players with Savant's leaderboards.
3. Check 7, the size report and `docs/DOWNLOADS.md`.

### 2026-12-15: match Savant's game IDs to Retrosheet's
**Done**
- `saber load` now reads the MLB schedule cached in M1 and builds `staging.game_crosswalk`, which pairs each Retrosheet `gid` with MLB's `game_pk`. All 2,430 games in 2025 match one to one, and every away team and final score agrees. Nothing was downloaded.
- Games that don't match are left out of the crosswalk, listed with a reason in `staging.game_matches`, and reported as a warning by `saber load` and `saber transform`.
- Added `reference/mlb_teams.csv`, which gives MLB's team ID for each Lahman franchise. Team names can't be used, because the Angels' differs.

**Decisions made**
- The owner approved one exception to hard rule 1: the MLB schedule is used to match game IDs, never for stats.
- Savant metrics: the owner asked to go with the recommended definitions. xwOBA uses Savant's expected value for batted balls and actual results for walks, strikeouts and hit by pitch, divided by `woba_denom`. Average exit velocity and hard-hit rate (95 mph or more) count only balls in play (`type = 'X'`), and hard-hit rate divides by those with a recorded speed. Compare a few players with Savant's own leaderboards before trusting them.

**Open questions**
- Adding 2015–2024 needs those seasons' schedules. `saber backfill` also downloads box scores, so it would need a schedule-only option, and MLB's terms need rechecking first (design doc §4).
- The agent safety, FIP and wOBA, evals and later questions in the entry below are still open.

**Next (M2)**
1. Savant: extend `saber fetch`, starting with a small sample to check whether fouls have a `launch_speed`. Then load, join through the crosswalk, and finish checks 5 and 6.
2. Steps 3 and 4 of the entry below: check 7, the size report and `docs/DOWNLOADS.md`.

### 2026-12-14: load the plays
**Done**
- `saber load` now fills `raw.retrosheet_plays` (193,767 rows, all columns) and builds `analytics.fct_plays` (189,311 regular-season plays). A Retrosheet load takes about 15 seconds, and the database is about 200 MB after a full load.
- Check 4 is finished. Runs match the final score of all 2,430 games. Fifteen batting and 12 pitching stats match the game tables for every player in every game, and the outs and bases carry over from each play to the next.

**Notes**
- `NP` rows, switch hitters' sides and extra-inning runners need care (design doc §5).

**Decisions made**
- Renamed `reached_on_error` to `reached_with_no_out_made` in `fct_batting_game` and `fct_team_game`. Retrosheet's `b_roe` is broader than errors: 1,503 in 2025, against 1,008 on errors only. `fct_plays.batter_reached_on_error` has the strict count.

**Open questions** (from a review of the plan; nothing decided or changed yet)
- Savant games: match `game_pk` to `gid` through the cached MLB schedule, on date, home team and game number? Tried on 2025: all 2,430 games matched one to one and every score agreed. Match teams by ID, because the Angels' name differs. It needs an exception to hard rule 1, for IDs only.
- Savant metrics: define them before loading. xwOBA uses actual results for walks, strikeouts and hit by pitch, divided by `woba_denom`. Exit velocity and hard-hit rate count only balls in play (`type = 'X'`); check whether fouls also have a `launch_speed`.
- Agent safety (M4): a read-only connection can still read local files such as `.env` through `read_text`. Opening DuckDB with `enable_external_access=false` and `lock_configuration=true` blocked it in a test.
- Our own FIP and wOBA in the MVP, so date ranges work? FanGraphs' numbers are season totals only.
- Evals: about 60 questions instead of 15–20, the first 15 written early, and a thin agent before Savant?
- Later: context library rules (show sample sizes with rates, describe slumps without predicting, always say fWAR), and for the lookback a small `dim_seasons` table for rule and tracking changes, with "latest loaded season" defined per source.

**Next (M2)**
1. Settle the two Savant questions above.
2. Savant: extend `saber fetch`, load, match games, and finish checks 5 and 6.
3. Check 7 (hand lookups on Baseball Reference), then the size report.
4. Write `docs/DOWNLOADS.md`: the Lahman download, and what to get by hand if a script is blocked.

### 2026-12-14: fetch and load FanGraphs
**Done**
- `saber fetch` now also downloads FanGraphs' season batting and pitching leaderboards, and `--source` fetches one source. 2025 took 24 requests and about 30 seconds.
- `saber load` fills two raw tables from those files: 1,470 batters and 873 pitchers. Added their staging tables, `fct_advanced_batting_season` (fWAR, wOBA, wRC+) and `fct_advanced_pitching_season` (fWAR, FIP), and a FanGraphs row in `source_coverage`.
- The FanGraphs half of check 4 passes: HR, BB, SO and innings match Lahman for every player, and every player is matched on both the FanGraphs and MLB IDs. FIP recalculated from Lahman's counts matches, and WAR adds up to 1,000.

**Notes**
- FanGraphs gives players who never batted a wOBA of 0. Staging makes it null.
- FanGraphs leaves out one of the 88 times reached on interference in 2025 (game `KCA202509180`). The test lists it.

**Decisions made**
- No FanGraphs membership for now (design doc §12.13). It is the fallback if the script is blocked.
- The fetch reads pages of 100 players, because `robots.txt` forbids asking for every row at once. It doesn't retry a page without data.
- Raw loads only the columns we use; the cached files keep the rest (design doc §7).

### 2026-12-14: allow scripted pulls from Savant, FanGraphs and Baseball Reference
**Done**
- Changed hard rule 6 in `CLAUDE.md`, and updated the brief, design doc and README to match. No code changed.

**Decisions made**
- The owner chose to script these sites instead of downloading by hand. Reason: Savant for 2015 to 2025 would be at least 300 files. MLB's terms prohibit automated scripts, so this accepts the risk of losing access.
- Scripts follow `robots.txt`, go one request at a time, and stop if blocked. They never work around a block; the fallback is a hand download.
- pybaseball was reviewed and not adopted: its FanGraphs and Lahman downloads appear broken, and it adds about a dozen dependencies.

### 2026-12-14: build the game tables and finish checks 1–3
**Done**
- Built `fct_games`, `fct_team_game`, `fct_batting_game`, `fct_pitching_game` and `source_coverage`. Row counts match the design doc, and 2025 has no known gaps.
- Moved the Lahman and Retrosheet comparison tests to the analytics tables. Validation checks 1–3 (design doc §10) pass with no differences.
- Added checks inside each game: player lines add up to the team line, team lines match the final score, and pitchers of record match their own lines.

**Decisions made**
- Runs by each side in a game are `home_score` and `away_score`. The first staging name, `home_runs_scored`, read like home runs.
- `source_coverage` gets an unmatched games column when Savant is added, because no source needs game matching before then.

**Next (M2)**
1. Merge PR #20, then the game tables PR, which is built on top of it.
2. Write `docs/DOWNLOADS.md`, profile `plays.csv`, then load plays and FanGraphs and finish check 4. This needs an answer on the FanGraphs membership (design doc §12.13).
3. Savant, then the size report.

### 2026-12-14: build the staging, dimension and season tables
**Done**
- Added `saber transform`, which rebuilds every staging and analytics table from `sql/` in one transaction. `saber load` runs it at the end.
- Built all 10 staging tables, `dim_players`, `dim_teams` and the season tables for batting, pitching, fielding and teams. Every row count matches the design doc.
- Added data tests: every key is unique, every player and team has a dimension row, and season plate appearances match Retrosheet for every player once times reached on interference are removed.
- A transform takes about 2 seconds and a full load with it about 13. The database is still about 154 MB.

**Decisions made**
- The owner approved the six proposed decisions in design doc §7.
- New: Retrosheet's yes-or-blank flags (win, loss, save, games started and so on) become 0 in staging, because a blank there means "no". All other blanks stay null (design doc §5).
- `staging.chadwick_people` keeps only people with a Retrosheet ID (25,849 of 528,405), because players are keyed on it.

**Next (M2)**
1. Second PR: `fct_games`, `fct_team_game`, `fct_batting_game`, `fct_pitching_game` and `source_coverage`. Move the comparison tests to the analytics tables, then finish checks 1–3 (design doc §10).
2. Step 5 of the replan entry below: `docs/DOWNLOADS.md`, then plays and FanGraphs, then Savant, then the size report.

**Notes**
- If one source fails in `saber load`, the transform is skipped, so analytics keeps the old data until a load succeeds or you run `saber transform`.
- Lahman leaves `finalGame` blank for 2025 players, so `dim_players` has no last-game date.

### 2026-12-14: propose the staging and analytics tables
**Done**
- The raw tables for M2 step 1 are finished and merged (PRs #15 to #19).
- Drafted the staging and analytics table designs, with expected row counts taken from the loaded data (design doc §7). No SQL is written yet.

**Waiting for the owner**
- The six proposed decisions in design doc §7 are not approved yet. Confirm or change them before building.

**Next (M2)**
1. On this branch (`m2a-models`), first PR: the `saber transform` command, all staging tables, `dim_players`, `dim_teams` and the four season tables.
2. Second PR: the four game tables and `source_coverage`. Move the comparison tests to the analytics tables, then finish checks 1–3 (design doc §10).
3. Step 5 of the replan entry below: `docs/DOWNLOADS.md`, then plays and FanGraphs, then Savant, then the size report.

**Notes**
- 2025 has two Max Muncys, two Luis Castillos and three Luis Garcias, which makes a good test that nothing joins on names.
- `uv` warns that the `uv_build` pin (below 0.12) is older than the installed `uv` (0.13.15). Builds still work.

### 2026-12-14: load the Chadwick Register
**Done**
- `saber load` now also fills `raw.chadwick_people` from the 16 register files: 528,405 people. All 1,470 of the 2025 players match on Retrosheet ID and have MLB and FanGraphs IDs, and their Baseball Reference IDs agree with Lahman's.
- Fixed a loading bug: DuckDB guessed the CSV quoting from a sample and shifted the columns of two minor league rows. The format is now stated in full, with a regression test. A one-time comparison of all ten raw tables with their files, using Python's CSV reader, found no differences.
- Fixed slow reloads: replacing the whole register took 77 seconds to commit. Tables that are replaced whole are now dropped and recreated in the same transaction, which takes 5 seconds and still rolls back.
- `saber load` gives a clear error when the database is open in another program.

**Size so far (2025, no plays, FanGraphs or Savant)**
- A load takes about 10 seconds into a new database and 12 as a reload.
- The database is about 87 MB when new, about 60 MB of it the register. After a reload it stays near 154 MB, because DuckDB keeps the freed space to reuse.

**Notes**
- Season tables still delete and insert rows. That is fast enough for 73,092 batting rows, but time it for plays and pitches, which are larger; the primary key is what makes it slow.

**Next (M2)**
1. Build the staging and analytics tables, `dim_players` and `dim_teams`. Move the comparison tests to them, then finish checks 1–3 (design doc §10).
2. Step 5 of the replan entry below.

### 2026-12-14: load Retrosheet games into raw tables
**Done**
- `saber load` now also fills four raw tables from the Retrosheet zip: games, team lines, batting and pitching. `--source` loads one source. The CSV loading code is shared with Lahman in `raw_load.py`.
- Loaded 2025: 2,478 games (2,430 regular season, the rest All-Star and postseason), 4,956 team lines, 73,092 batting lines and 21,368 pitching lines. Loading both sources takes about 7 seconds, and the database file is about 25 MB.
- Compared the two sources for the 2025 regular season, by player and team. Every player matches on games, 16 batting stats and 20 pitching stats, and all 30 teams match on games, their record and 20 other stats. Team earned runs differ for 14 teams, for a known reason (design doc §5). These are now data tests.

**Next (M2)**
1. Load the Chadwick Register into a raw table, for `dim_players`.
2. Build the staging and analytics tables, `dim_players` and `dim_teams`. Move the comparison tests to them, then finish checks 1–3 (design doc §10).
3. Step 5 of the replan entry below.

### 2026-12-14: load Lahman into raw tables
**Done**
- Added `saber load`, which fills five raw tables from the Lahman files: batting, pitching, fielding, teams and people. All five load in one transaction, and loading twice gives the same result.
- Loaded 2025 in under 2 seconds: 1,692 batting, 1,015 pitching, 2,244 fielding and 30 team rows, plus 24,270 people (all seasons). The database file is about 11 MB.
- Added data checks: wins equal losses (2,430), player home runs add up to every team's total, and every 2025 player has a Retrosheet ID that nobody else shares.

**Notes**
- `retroID` repeats for 21 IDs in the people file. No 2025 player is affected, and in a sample of four the most recent last game was in 1993. Check again before building `dim_players` for more seasons.

**Next (M2)**
1. Load the Retrosheet 2025 games into raw tables.
2. Build the staging and analytics tables, `dim_players` and `dim_teams`, then checks 1–3 (design doc §10).
3. Step 5 of the replan entry below.

### 2026-12-14: clear out the MLB Stats API pieces
**Done**
- Moved the MLB Stats API table files to `sql/raw_mlb/`. `create_raw_tables` now creates only the tables in `sql/raw/` (none yet) unless it is given another folder, and a test checks that the MLB tables stay out of the warehouse.
- Removed the `advance` command and its test, and the sim clock line in `saber status`.
- Updated wording that still described the season replay. The MLB Stats API client, loader and tests are kept for live data.

**Next (M2)**
- Steps 4 and 5 of the replan entry below: `saber load` with the season, game, player and team tables, starting with Lahman.

### 2026-12-14: download and check Lahman 2025
**Done**
- Downloaded the 2025 Lahman CSVs and readme from SABR into `data/raw/lahman/` (28 files, about 42 MB). Every file size matches SABR's listing. Nothing is loaded into the database yet.
- Read the license: CC BY-SA 3.0, with credit to SABR.
- Checked the 2025 rows: all 1,470 players have a Retrosheet ID, all 30 teams have a Retrosheet code and a division, and wins equal losses (2,430 each).
- Updated the brief and design doc §4, §5 and §12.6.

**Notes for the loader**
- Batting has no PA column, so calculate it (design doc §5).
- `Teams`, `People`, `Parks` and `Schools` start with a byte order mark, which must be stripped.

**Next (M2)**
- Steps 3 to 5 of the replan entry below. Step 1 is done, and `saber fetch` (step 2) is committed on the `m2a-fetch` branch.

**Open questions**
- Unchanged from the replan entry below, except that Lahman's license is settled.

### 2026-12-14: replan around four sources, 2025 first
**Done**
- Used `/replan` to change the data sources. Updated the brief, design doc, `CLAUDE.md`, README and context README; no code changed.
- Reviewed the access terms for each source and public code to build on (design doc §4 and §7).

**Decisions made**
- Build on four sources: Lahman (seasons), Retrosheet (games and plays), Baseball Savant (tracking) and FanGraphs (advanced metrics). Reason: the owner wants pitch-level data and advanced metrics, which Retrosheet lacks.
- Load only 2025 from every source first, then extend back to 2015. Reason: measure size and load time before adding years or considering a cloud database.
- Hard rule 1 changed from "Retrosheet is the only source of stats" to "every stat has one named source".
- Savant and FanGraphs files are downloaded by hand: MLB's terms prohibit scripts, and FanGraphs supports only its member export.
- The MLB Stats API waits until live data is needed, so the planned 2025 check against its cached games is dropped. Lahman and Retrosheet check each other instead.
- Lahman replaces the planned season tables and `reference/team_seasons.csv`.
- The 1961 target and the 1961 file check are dropped.
- Rejected: Retrosheet only (no tracking data or WAR); Savant and FanGraphs as the base (no game results); loading 2015 onward at once (size unknown, and at least 300 Savant files by hand).

**Next (M2)**
1. Download Lahman by hand, read its license, and confirm its columns for 2025.
2. Build `saber fetch` for the Retrosheet 2025 zip and the Chadwick Register.
3. Move the MLB Stats API table files to `sql/raw_mlb/`, so they are not created in the warehouse. Remove the `advance` stub and its test, and update the old wording in `__init__.py`, `config.py`, `load.py`, `cli.py`, `ingest/backfill.py` and `pyproject.toml`.
4. Build `saber load` and the season, game, player and team tables, then checks 1–3 (design doc §10).
5. Write `docs/DOWNLOADS.md`, then add plays and FanGraphs, then Savant, then the size report.

**Open questions**
- Lahman's license, Savant permission for the lookback, FanGraphs membership, full careers, and local or cloud (design doc §12.6 and §12.12 to §12.15).

### 2026-12-14: plan the warehouse tables and test the source
**Done**
- Used `/replan` to design the warehouse tables. Updated the brief, design doc and `CLAUDE.md`; no code changed.
- Profiled Retrosheet's 2025 season zip and biographical zip outside the repo.
- Compared 2025 with the cached MLB Stats API games in memory: all 30 win-loss records and every team total compared match. Player totals match for the 823 batting and 1,001 pitching lines whose names matched; the rest are spelled differently, and only their plate appearances or batters faced were compared. These checks still need to become tests.
- Reviewed public Retrosheet SQL projects (design doc §7).

**Decisions made**
- Add season tables for batting, pitching and teams, built from the game tables. Reason: simpler, safer SQL for the agent.
- Write our own SQL and use public projects as references only, because of their licenses and different source files.
- Add a hand-made `reference/team_seasons.csv` for names, leagues and divisions. Hard rule 1 now allows this one exception; stats still come only from Retrosheet.
- Check the 1961 file before settling the staging rules.
- Rejected: game tables only (the agent re-adds game rows for every season question); adopting baseball.computer (new tools, restrictive license, less learning).

**Next (M2)**
1. Build `saber fetch` and `saber load` for one season, and record size, time and row counts.
2. Fetch 1961 and answer design doc §12.11, then settle the staging rules.
3. Do the cleanup in step 3 of the entry below (move the MLB Stats API tables, remove `advance`).
4. Write `reference/team_seasons.csv`, starting with 2025.
5. Build the staging, game and season tables, then turn 2025 checks 1–3 and check 6 into tests.
6. Choose the history range with the owner, load it, then run the checks for every season.

**Open questions**
- How far back to load, whether the 2026 file is complete, how to group relocated franchises, and how messy older seasons are (design doc §12.7, §12.8, §12.10, §12.11).

### 2026-12-14: replan around a Retrosheet warehouse and chat
**Done**
- Used `/replan` to change the MVP goal. Updated the brief, design doc, `CLAUDE.md`, README, context README and four skills; no code changed.
- Checked the sources online: Retrosheet lists season CSVs through 2026 (updated Dec 11, 2026), and the MLB Stats API lists 2,429 final games for 2026. No Retrosheet file has been opened yet.

**Decisions made**
- The MVP is now a chat agent for exploring many seasons of game data. The season replay, sim clock and `saber advance` are dropped, and the replay moves to the roadmap with the scout. Reason: the replay served leading-indicator questions, which also need Statcast and are a later goal.
- Retrosheet is the only source in the warehouse. The MLB Stats API checks 2025 now and supplies live 2027 data after the MVP.
- Regular season only. Start with 2025, measure size and load time, then choose how far back to go; the target is 1961.
- Baseball Reference is for a fixed list of hand lookups, never scripted.
- Hard rule 1 (no future data) is retired for the MVP and must return with any prediction work. Rules 4, 5 and 6 changed to fit Retrosheet.
- Play-by-play is the first addition after the MVP.
- Rejected: keeping the replay plan (the chat would cover 2025 only); Lahman (season totals that mostly repeat Retrosheet); the MLB Stats API for history (about 2,400 requests per season and "non-bulk" terms); Statcast now (much more data before the chat works).

**Next (M2)**
1. Open Retrosheet's 2025 zip and the biographical files: confirm columns, `gametype` values, game count, and whether teams have leagues and divisions (design doc §12.9).
2. Build `saber fetch` and `saber load` for one season, and record size, time and row counts.
3. Move the MLB Stats API table files to `sql/raw_mlb/`, so they are created only in the temporary validation database. Remove the `advance` stub, and update the old wording in `__init__.py`, `config.py`, `load.py`, `cli.py`, `ingest/backfill.py` and `pyproject.toml`, plus the `advance` test in `tests/test_smoke.py`.
4. Build the staging and analytics models, basic standings, and the player and team season lines, then 2025 checks 1–3 (design doc §10).
5. Choose the history range with the owner, load it, then run checks 4 and 5.

**Open questions**
- How far back to load, whether the 2026 file is complete, where leagues and divisions come from, and how to group relocated franchises (design doc §12.7 to §12.10).

### 2026-12-13: replan M2 around validated stats
**Done**
- Used `/replan` to review the plan. Updated the brief and design doc; no code changed.

**Decisions made**
- M2 now includes an explicit full-season load, standard player and team season stats, and a fixed list of validation checks (design doc §8 and §10). M3 keeps the leaderboards, remaining standings metrics and dashboard.
- Reason: every later milestone relies on these numbers, and the old plan checked only final-day standings.
- Stats are built and validated against the full 2025 season before any day-by-day replay. `saber reset` moves to the end of M2.
- Lahman 2025 is the outside source for player and team totals. It stays out of the database, so the no-future-data rule holds.
- Advanced stats (FanGraphs, Statcast) and player fielding stats stay out of the MVP.
- Rejected: keeping the old plan (player stat errors could surface as late as M4) and adding advanced stats now (new data sources, puts the agent at risk).

**Next (M2 continued)**
1. Add `sim_state` and `saber advance`; `status` shows the clock.
2. Load the full season into the real database with `saber advance --to 2025-09-28`.
3. Build the staging and analytics models (`transform.py`), then basic standings and the standings checks.
4. Try the Lahman 2025 files on one team (design doc §12.6).
5. Build the player and team season lines, then the Lahman checks.
6. Add `saber reset` and the replay check.

**Open questions**
- Do the Lahman 2025 files cover every stat we check, and how well do players match on name and team? (design doc §12.6)

### 2026-12-13: replan skill
**Done**
- Added the project skill `.claude/skills/replan/`. Run `/replan [idea or proposal file]` to think through a change of direction, see its impact, and update the planning docs together once you approve the exact text.
- Adapted from two public MIT-licensed skills: OpenSpec's `explore` (the conversation) and BMAD's retired `correct-course` (the impact analysis).
- Checked the impact search against two sample changes; a live `/replan` session has not been tried yet.

**Decisions made**
- It edits planning docs only. Code changes become next steps for a working session.
- It runs only when you type `/replan`, and stops for approval before editing and again before committing.
- `/tutor` stays read-only; its proposals can be handed to `/replan`.

**Next**
- Try `/replan` on a real question about the plan.
- Continue M2 from the "M2 raw tables and daily load" entry below.

**Open questions**
- None.

### 2026-12-13: tutor learning record
**Done**
- `/tutor` now keeps a learning record in `tutor-notes/learning-record.md`: what you showed you understand, what you mixed up, and when to revisit it.
- It reviews due concepts at the start, checks understanding after a substantial idea, and gives hints in quizzes before the answer.
- Ideas came from three public MIT-licensed skills, written in our own words: Matt Pocock's `teach`, `agent-tutor-skill` and `socratic-quiz`. A live `/tutor` session has not been tried yet.

**Decisions made**
- The tutor updates the learning record without asking; other notes still need your OK. `guard.py` did not change.
- Simple revisit dates instead of a scheduling algorithm; no points, badges or multiple-choice quizzes.
- The record is gitignored, so it exists only in the folder where `/tutor` runs.

**Next**
- Try `/tutor` and check that it writes the record and is blocked from editing `README.md`.
- Continue M2 from the "M2 raw tables and daily load" entry below.

**Open questions**
- None.

### 2026-12-13: debugging notes
**Done**
- Added a short "Debugging" section to `CLAUDE.md`: how to trace a wrong number through the layers, and the usual suspects.
- The general method is now a personal skill on the owner's machine (`~/.claude/skills/systematic-debugging/`), adapted from the public Superpowers repo (MIT). Not tried on a real bug yet.

**Decisions made**
- General skills go in the personal folder; project skills are only for this project's workflows. Personal skills are not in this repo, so cloud sessions and other computers will not have them.
- Copied one skill instead of installing the full Superpowers plugin, which loads its own workflow in every session.

**Next**
- Continue M2 from the "M2 raw tables and daily load" entry below.
- Consider the `duckdb-skills` plugin once the real database exists.

**Open questions**
- None.

### 2026-12-12: tutor skill
**Done**
- Added the project skill `.claude/skills/tutor/`. Run `/tutor [topic]` to learn about the project, get quizzed or brainstorm, with no changes to the project.
- A hook (`guard.py`) checks every tool call in a tutor session against a read-only list and blocks the rest; `query.py` runs one read-only `select`.
- Tests for both in `tests/test_tutor.py`. The hook's launch command was tested by hand; a live `/tutor` session has not been tried yet.

**Decisions made**
- The tutor writes only `.md` and `.sql` files in `tutor-notes/` (gitignored). A change proposal takes effect only when the owner gives it to a working session.
- Tutor sessions are exempt from updating this file.
- The guard is an allowlist and blocks when it cannot check a call. It lasts until you leave the conversation, so project work needs a new session.

**Next**
1. Merge the `tutor-skill` PR, then try `/tutor` and ask it to edit `README.md`; it should be blocked.
2. Continue M2 from the entry below; the `m2-raw-load` PR has merged (PR #6).

**Open questions**
- None.

### 2026-12-12: M2 raw tables and daily load
**Done**
- M1 branch merged (PR #5); new branch `m2-raw-load`.
- `db.py` and four raw tables in `sql/raw/`: typed columns with primary keys.
- `load_day` in `load.py`: replaces one `completed_date` in a single transaction; suspended games load on the day they finished.
- Trial load of the full season into an in-memory database (83 seconds): 2,430 games, 162 per team, player runs and hits match team totals. The real database is not created yet.
- 39 tests pass (9 new).

**Decisions made**
- Raw tables hold only the stats the MVP needs, as typed columns, not JSON blobs.
- Innings are stored as outs; the API's win-loss records are not loaded because their as-of date is unverified.
- `saber advance` never fetches: on a missing file it stops and says to run `saber backfill` (design doc §5).
- Retrosheet is not needed for 2025; revisit if we go beyond 2025 with daily API pulls.
- Live data would need `backfill` to re-fetch recent days (design doc §12.5).

**Next (M2 continued)**
1. Review and merge the `m2-raw-load` PR.
2. Add `sim_state`, `saber advance` and `saber reset`; advance rejects dates outside the season and `status` shows the clock.
3. Add staging and analytics models (`transform.py`), then the standings reconciliation test.

**Open questions**
- None.

### 2026-12-12: M1 ingestion and raw cache
**Done**
- `saber backfill [--start --end]`: cache-first fetch of one schedule per day and one boxscore per final game, about 1 request per second, with retries (`src/saber/ingest/`).
- `saber verify [--start --end]`: offline checks of the cache (files present, game count, scores, player sums, pitching decisions).
- Ran the full season on the owner's machine: 195 schedules and 2,430 boxscores, about 410 MB in `data/raw/`. `saber verify` found 0 problems.
- 30 tests pass; none use the network.

**Decisions made**
- Added `httpx` as the HTTP client.
- Boxscore is enough for MVP stats, including W/L/SV; the live feed is not needed.
- Pick final games with `codedGameState = 'F'` and `officialDate` equal to the schedule date. Postponed games still report `abstractGameState` "Final".
- Suspended games load on the day they finished (`completed_date`), not their `officialDate`, so no result shows early. Updated hard rule 1 in `CLAUDE.md` and design doc §5. The load itself is M2 work.
- Season window Mar 18 to Sep 28, 2025 confirmed by the API.

**Next (M2: staging/analytics, sim clock, reconciliation)**
1. ~~Review and merge the `m1-ingestion` branch.~~ Merged Dec 12, 2026 (PR #5).
2. Write `db.py`, the raw table DDL in `sql/raw/`, and an idempotent load for one `completed_date`. Test it with a suspended game.
3. Add `sim_state` and `saber advance`, then staging and analytics models and the standings reconciliation test.

**Open questions**
- ~~Should `advance` also fetch missing files?~~ Decided Dec 12, 2026: no, it stops and says to run `saber backfill`. Live data would need `backfill` to re-fetch recent days. (design doc §12.4 and §12.5)
- ~~Retrosheet fallback~~ Closed Dec 12, 2026: not needed for 2025. Revisit if we go beyond 2025 with daily API pulls. (design doc §12.3)

### 2026-12-11: start-session skill
**Done**
- Added the project skill `.claude/skills/start-session/SKILL.md`. Run `/start-session` at the start of each session: it protects uncommitted work, checks the branch, pulls (fast-forward only), summarizes what changed, and reads this file to propose the task.
- `/wrap-session` now ends with a handoff line that starts with `/start-session`, so the two skills chain together.

**Decisions made**
- The skill runs only when you type `/start-session` (`disable-model-invocation: true`), because it pulls and can switch branches.
- Pull uses `--ff-only`; if local and GitHub have diverged, it stops and asks instead of merging.

**Next**
- Unchanged: M1 plan in the "Design doc and M0 setup" entry below.
- Clone the repo locally in VS Code and try `/start-session` in a local session.

**Open questions**
- None new.

### 2026-12-11: wrap-session skill
**Done**
- Added the project skill `.claude/skills/wrap-session/SKILL.md`. Run `/wrap-session` at the end of each session: it summarizes the session, updates this file, runs safety checks and tests, and waits for your OK before it commits, pushes or opens a PR.

**Decisions made**
- The skill runs only when you type `/wrap-session` (`disable-model-invocation: true`), because it commits and pushes.
- It keeps this file's real format (Status table and dated session log), which has more sections than just Done / Next / Open questions.

**Next**
- Unchanged: M1 plan in the entry below.

**Open questions**
- None new.

### 2026-12-11: Design doc and M0 setup
**Done**
- Wrote `docs/DESIGN.md`: data flow, fetch vs load split, sim clock and no-leakage rule, edge cases, layers, agent tiers, testing.
- Set up the project with `uv` (Python 3.13, `uv.lock`), src layout (`src/saber/`), ruff, and pytest.
- `saber` CLI: `status` works; `backfill` and `advance` are stubs that exit with code 2.
- `config.py`: data and database paths from env/.env; season window for 2025.
- 5 smoke tests pass; ruff is clean.
- Added `.gitignore` (data, DB, .env), `.env.example`, `context/README.md`, README quick start, and this file and `CLAUDE.md`.

**Decisions made**
- uv over pip+venv; src layout; ruff + pytest without pre-commit hooks; design doc in the repo as markdown.
- argparse (stdlib) for the CLI instead of Typer, to avoid a dependency for now.
- Only `duckdb` and `python-dotenv` installed; httpx, streamlit and anthropic get added in the milestone that needs them.
- ruff `DTZ` rules enabled so naive `date.today()` and `datetime.now()` calls get flagged.
- Season window: Mar 18 to Sep 28, 2025 (in `config.py`; verify the dates in M1).

**Next (M1: ingestion and raw cache)**
1. Add an HTTP client (`httpx`; ask first) and write `saber.ingest`: schedule per day and boxscore per game, cache-first, throttled, with retries.
2. Verify the endpoint shapes and season dates against real responses; settle open questions 1–2 in the design doc.
3. Implement `saber backfill [--start --end]`; test with fixtures (no network in tests).
4. Run on your own machine: this cloud container's network does not allow `statsapi.mlb.com`. The brief plans M1 in VS Code anyway.

**Open questions**
- Design doc §12: suspended games, boxscore vs live feed, Retrosheet spike, whether `advance` should fetch.
- Optional: a shared `.claude/settings.json` that pre-approves `uv run pytest` and `ruff` and blocks Claude from reading `.env` and `data/`. Not added this session because writing permission settings needs your approval.
- `.mcp.json`: no MCP servers needed yet; revisit at M3 or M4.
