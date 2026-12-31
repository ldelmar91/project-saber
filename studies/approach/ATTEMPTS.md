# Attempt log: the 2025 approach study (S1)

Every run of a test goes here, failures included, in the session it happened. Entries are never deleted or rewritten. The plan and its pass marks are in [PLAN.md](PLAN.md).

## Dry run for Stage 1 (Dec 30, 2026)
**Not a result.** No check was run on the real games as they stand. `dry_run.py` shuffled them, added effects of known size and counted how often each check found them. Building half only.

**Checks 1 and 2: how high must the true correlation be to pass at least 80% of the time?**

| Check | Pass mark | True r needed |
|---|---|---|
| 1, decisions | 0.5 | about 0.55 |
| 1, contact | 0.5 | about 0.55 |
| 1, bat speed | 0.8 | between 0.80 and 0.85 |
| 2, approach score | 0.4, and above wOBA's | about 0.45 |

A true value exactly at the mark passes about half the time. Check 2 assumed hitters' true wOBA varies by 30 points, which gives wOBA a month-to-month r of about 0.22.

**Check 3: chance of finding a planted change, at the plan's mark**

| Planted change | Size (runs per 100 pitches) | Decisions | Contact | Swing |
|---|---|---|---|---|
| Every hitter drifts every month | 0.05 | 17% | 18% | 100% |
| | 0.10 | 76% | 83% | 100% |
| | 0.15 | 100% | 100% | 100% |
| One hitter in four slumps for one month | 0.20 | 12% | 12% | 96% |
| | 0.40 | 48% | 55% | 100% |
| | 0.60 | 94% | 96% | 100% |

A change of 0.10 is about 1.7 points of whiff rate, or 0.6 mph of bat speed.

**What it showed**
1. **Check 3's mark is looser than it looks.** It passes if any one of three parts beats 95% of shuffles. With no real change at all, that happens 15.6% of the time, not 5%. Asking for 98.3% (5% shared among three parts) brings it to 4.9%. At 0.10, the chance of finding a drift falls to 57% for decisions and 69% for contact. At 0.15 it is still 99% or more.
2. **Short slumps in a few hitters are hard to see** in decisions and contact, unless they are large.
3. **Check 3 is very sensitive for bat speed.** Anything that differs between months could trip it, including ballparks, opponents and tracking equipment. Shuffling single games also breaks up series, where a hitter sees the same park and pitching staff for days.

## Stage 1, main run (Dec 31, 2026)
Code at commit `2ee9d19`, run once with `run_stage1.py`. Building half only. Brackets hold 95% intervals.

| Check | Mark | Result | |
|---|---|---|---|
| 1. Measured well (278 stretches) | decisions 0.5 | 0.66 (0.57 to 0.74) | Pass |
| | contact 0.5 | 0.63 (0.56 to 0.70) | Pass |
| | bat speed 0.8 | 0.98 (0.98 to 0.99) | Pass |
| 2. Stable (545 pairs of months) | approach score 0.4, and above wOBA's | 0.45 (0.37 to 0.52), against 0.20 (0.10 to 0.29) for wOBA | Pass |
| 3. Does it move? | any part above 98.3% of shuffles | decisions 69.4%, contact 24.7%, swing 100% | Pass, on swing alone |

The size of month-to-month changes, as a multiple of the usual shuffled season: decisions 1.04, contact 0.95, swing 1.67.

## Stage 1, variations (Dec 31, 2026)
Same run. These can't replace the main result.

| Variation | Decisions | Contact | Swing or bat speed |
|---|---|---|---|
| Check 3, shuffling whole series: share of shuffles beaten | 60.8% | 33.5% | 100% (1.34 times the usual change) |
| Check 1, 300 pitches in each half | 0.59 | 0.58 | 0.98 |
| Check 1, 500 pitches in each half | 0.68 | 0.70 | 0.99 |

Three of Stage 1's five allowed variations are used.

**Also printed by the main run, and left out of the tables above.** Check 1: approach score 0.52 (0.42 to 0.60), wOBA 0.19 (0.06 to 0.33). Check 2: decisions 0.62 (0.53 to 0.69), contact 0.60 (0.52 to 0.67), swing 0.95 (0.94 to 0.96).

## Stage 1, review (Dec 31, 2026)
A fresh AI reviewer tried to disprove the result. Its tests were chosen after seeing the result, so they explain it and can't replace it. Building half only.

**Verdict: the pass stands, but it only shows that bat speed moves slightly and briefly.**

| Objection | Evidence | Settled |
|---|---|---|
| The combined approach score wasn't shown to move | It beats about 85% of shuffles (1.07 times the usual change) | Accepted. Rechecked separately |
| "Decisions and contact don't move" is too strong | Drifts below about 0.10 runs per 100 pitches (decisions) and 0.06 (contact) would be missed, and so could slumps in a quarter of hitters | Accepted. The wording is "no movement detected" |
| Bat speed's movement fades within about 25 games | Shuffling 10-game blocks removes it (63% to 68% of shuffles beaten). Games 25 apart no longer resemble each other. That shuffle often misses slow drifts, so they aren't ruled out | Accepted. Rechecked separately. Stage 3's dry run must include it |
| A minority of hitters drive it | 14% of hitters beat 95% of their own shuffles, where chance gives 5% | Accepted. Say "some hitters" |
| Swing was almost sure to pass | The movement is about 0.3 mph a month | Accepted. Report the size first |
| Check 2 might only reflect the steady swing part | Without swing, the score's r rises to 0.53. Contact and swing trade off | The check holds, but its interval (0.37 to 0.52) crosses the mark |
| Gaps in this log | The numbers above were missing. The dry run's whole-check confirmation used the first mark (95%) and 100 shuffles | Added here |

Bat speed still moved after adjusting for ballpark, pitch type and speed, location, batting side, pitcher hand, missed time and weekly averages (at least 99.5% of shuffles beaten each time). Not tested: the individual pitchers faced, and whether 1 mph is worth the same when one hitter's own speed changes.

## Dry run for Stage 2 (Dec 31, 2026)
**Not a result.** Neither test was run on the real games as they stand. `dry_run_stage2.py` shuffled them, added effects of known size and counted how often each test found them. Building half only, 400 tries for each case.

**Who is good?** The link is the true correlation between approach and wOBA, before luck blurs it. It assumes hitters' true wOBA varies by 30 points, that chase and whiff rate have an r of 0.6 between two sets of 400 pitches, and that they explain a separate share of wOBA from approach.

| True link | r we would see | Reaches 0.3 | Also beats chase and whiff, if their link is 0.4 | If their link is 0.6 |
|---|---|---|---|---|
| 0.4 | 0.22 | 8% | 7% | 3% |
| 0.5 | 0.27 | 34% | 33% | 13% |
| 0.6 | 0.33 | 69% | 68% | 40% |
| 0.7 | 0.38 | 93% | 92% | 74% |
| 0.8 | 0.44 | 99% | 99% | 93% |

**When is he better?** Here each change in approach moves wOBA by exactly what the approach score says it is worth, about 48 points for each run per 100 pitches.

| Change in approach each period (runs per 100 pitches) | Worth in wOBA | r we would see | Reaches 0.10 | Interval above zero |
|---|---|---|---|---|
| 0.10 | 5 points | 0.01 | 0% | 6% |
| 0.15 | 7 points | 0.03 | 2% | 13% |
| 0.20 | 10 points | 0.05 | 7% | 30% |
| 0.30 | 14 points | 0.10 | 53% | 88% |
| 0.50 | 24 points | 0.23 | 100% | 100% |

With no change planted, r averages 0.00 and usually varies by 0.034. These figures are generous: approach explains all of the planted change in wOBA, and each change lasts exactly one period.

**What it showed**
1. **"Who" works if the link is strong.** It passes at least 80% of the time only when the true link is about 0.65 or more.
2. **"When" would almost surely miss a real effect.** Stage 1 saw the approach score's months change 1.07 times as much as shuffled ones. A monthly drift of 0.15 would have looked larger than that 93% of the time, so real changes are probably smaller. At 0.15, this test passes 2% of the time.
3. **So a failure on "when" couldn't tell "approach doesn't matter" from "too small to see in one season".** Only a pass would mean something: chance alone reaches the mark in about 0% of tries.
