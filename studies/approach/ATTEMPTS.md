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

## Stage 2, main run (Dec 31, 2026)
Code at commit `40861e7`, run once with `run_stage2.py`. Building half only. Each r is against wOBA in games the explainer didn't see. Brackets hold 95% intervals.

| Test | Mark | Result | |
|---|---|---|---|
| Who is good? (154 hitters) | 0.3, and above chase and whiff together | 0.225 (0.098 to 0.340), against 0.227 (0.117 to 0.376) | **Fail**, on both |
| When is he better? (645 periods) | 0.10, with the interval above zero | 0.009 (-0.059 to 0.080) | **Can't tell** |

The parts, from the same run. They don't decide anything.

| Explainer | Who | When |
|---|---|---|
| Decisions | 0.149 (0.020 to 0.270) | -0.026 (-0.085 to 0.035) |
| Contact | -0.147 (-0.283 to -0.009) | 0.026 (-0.038 to 0.093) |
| Swing | 0.203 (0.048 to 0.351) | 0.029 (-0.029 to 0.081) |
| Chase rate | -0.132 (-0.251 to -0.008) | -0.003 (-0.065 to 0.057) |
| Whiff rate | 0.152 (0.005 to 0.296) | -0.058 (-0.120 to 0.005) |
| Chase and whiff together | 0.227 (0.117 to 0.376) | 0.083 (0.047 to 0.150) |

Chase and whiff together get the best weights for these same hitters, so their r can't fall below zero and sits above zero even by luck. On games dealt out at random it came to 0.110 for "who" and 0.091 for "when".

## Stage 2, variations (Dec 31, 2026)
Same run. These can't replace the main result. Two of Stage 2's five are used.

| "When" with periods of | Periods | Approach score | Swing alone |
|---|---|---|---|
| 300 pitches | 872 | 0.028 (-0.025 to 0.080) | 0.015 (-0.036 to 0.063) |
| 500 pitches | 510 | 0.046 (-0.029 to 0.122) | 0.059 (-0.017 to 0.134) |

The other rows that the variations printed:

| Explainer | 300 pitches | 500 pitches |
|---|---|---|
| Decisions | 0.000 (-0.050 to 0.053) | 0.022 (-0.051 to 0.095) |
| Contact | 0.035 (-0.018 to 0.088) | 0.020 (-0.053 to 0.095) |
| Chase rate | -0.008 (-0.063 to 0.045) | -0.043 (-0.111 to 0.021) |
| Whiff rate | -0.045 (-0.095 to 0.001) | -0.040 (-0.114 to 0.035) |
| Chase and whiff together | 0.047 (0.025 to 0.108) | 0.071 (0.037 to 0.151) |

## Stage 2, review (Dec 31, 2026)
A fresh AI reviewer looked for bugs that could hide a real effect, and for ways the numbers flatter the score. It found no bug, and a separate rebuild matched every main number. Its tests were chosen after seeing the result, so they explain it and can't replace it. Building half only.

**Verdict: both results stand. "Who" is a real, moderate link that fell short of the mark, not the absence of a link.**

**Correction to the main run's entry above.** It gives chase and whiff's chance level as 0.110 for "who" and 0.091 for "when". Those came from a single random deal. Over 300 deals the averages are 0.104 and 0.057. So the real 0.083 for "when" beats about 88% of shuffled seasons, which is still not a finding.

| Objection | Evidence | Settled |
|---|---|---|
| The 0.3 mark was hard to reach | wOBA in half a season is so noisy that a perfect link would show an r of about 0.48. Reaching 0.3 needs a true link of about 0.63. If the score's run values were exactly right, it would reach 0.3 in about 44% of tries | Accepted. Rechecked, except the 44%. The mark was set in advance, so the fail stands |
| 0.225 isn't "no link" | It implies a true link of about 0.47 (0.24 to 0.70) | Accepted. The estimate was rechecked, its range was not |
| "Fail, on both" is too strong | On hitters not used to fit the weights, chase and whiff get 0.13 to 0.19. The fitted weights also reward more misses, probably as a stand-in for power | Accepted. The second half of the mark is a tie with a flattered rival. The fail rests on the first half |
| A miss is probably overcharged when comparing hitters | At equal bat speed, hitters who make more contact get less from each ball they touch. Leaving contact out gives 0.279. No reweighting tried reaches 0.3 | A diagnosis only. New weights would need unseen data |
| "When" had almost no signal to test | A period's change in approach barely agrees between odd and even games (r of 0.06; swing alone 0.52) | Accepted. Rechecked. It supports "can't tell" |
| What "when" does rule out | Only usual changes above about 0.28 runs per 100 pitches, larger than any we expect | Added here |
| Rows missing from this log | The variations' other explainers | Added above |

Adjusting for opponent, ballpark and platoon side gives 0.21 for "who" and 0.015 for "when". Splitting games at random, not odd and even, never reached either mark in 200 and 300 tries.

The reviewer first ran two of its scripts with part-time hitters included, against its instructions, and reran them without. It computed nothing about the held-back hitters.

## Held-back hitters: Stage 1's checks (Dec 31, 2026)
Opened once, with the owner's approval, using `run_held_back.py` at commit `1f18205`. The checks and the scoring SQL are the code frozen before Stage 1. 154 hitters. Only Stage 1 was run, because it is the only stage that passed.

| Check | Mark | Held-back half | Building half | |
|---|---|---|---|---|
| 1. Measured well (269 stretches) | decisions 0.5 | 0.66 (0.57 to 0.72) | 0.66 | Pass |
| | contact 0.5 | 0.74 (0.66 to 0.80) | 0.63 | Pass |
| | bat speed 0.8 | 0.98 (0.97 to 0.99) | 0.98 | Pass |
| 2. Stable (561 pairs of months) | approach score 0.4, and above wOBA's | 0.59 (0.51 to 0.66), against 0.10 (0.01 to 0.19) | 0.45, against 0.20 | Pass |
| 3. Does it move? | any part above 98.3% of shuffles | decisions 77.1%, contact 68.6%, swing 100% | 69.4%, 24.7%, 100% | Pass, on swing alone |

Changes as a multiple of the usual shuffled season: decisions 1.05, contact 1.03, swing 1.77.

The same variations ran too. Shuffling whole series: decisions 66.7%, contact 49.1%, swing 100% (1.47 times). Check 1 with 300 pitches in each half: decisions 0.64, contact 0.69, bat speed 0.98. With 500: 0.71, 0.77 and 0.99.

**Verdict: the held-back half agrees with the building half on every check.** The reviewer's later diagnostics, such as how fast bat speed's movement fades, were not repeated here.
