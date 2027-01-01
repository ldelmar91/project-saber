# Plan: the 2025 approach study (S1)

_**Approved by the owner, Dec 30, 2026,** before any score or result was calculated. Only rows had been counted. The rules are in [design doc §10](../../docs/DESIGN.md), "Studies"._

## 1. The question
When a hitter slumps or gets hot, did his approach change, and does it change before his results do?

S1 answers three smaller questions in order, and stops for the owner after each:
1. Can approach be measured well enough to notice when one hitter's changes?
2. Does it explain results it hasn't seen?
3. Do labels such as "Slipping" and "Off his game" come in a meaningful order?

## 2. What is already known

| Finding | Source | What it means here |
|---|---|---|
| A combined decisions, contact and power score exists. It explains 59% of the differences in the same season's wRC+ and 29% of the next season's; wRC+ itself explains 23%. Its decision and contact parts are reliable at 400 pitches | [Process+](https://pitcherlist.com/what-is-process-pitcher-lists-new-all-encompassing-hitting-stat/) | The score alone isn't new. It compares hitters with the league, not with themselves |
| SEAGER rewards taking bad pitches and swinging at hittable ones | [SEAGER](https://www.baseballprospectus.com/news/article/93876/the-crooked-inning-seager-reliability-and-risers/) (paywalled; known only from [a public description](https://skykalkman.substack.com/p/simple-seager)) | Its reliability figures are unread |
| One swing-decision score was dropped by its author because it partly measured how many strikes a hitter sees | [Salorio](https://adamsalorio.substack.com/p/a-closer-look-at-swing-decision-metrics) | Compare each choice with what others do on the same pitch |
| Bat speed and swing length depend on timing, count and location, so raw averages mislead | [Powers and Yurko](https://arxiv.org/abs/2507.01238) (results section read in summary) | Adjust for count and location |
| Average bat speed is reliable after about 30 swings | [FanGraphs](https://blogs.fangraphs.com/swing-swing-by-the-small-sample-rejects) | It should show a change soonest |
| Hot and cold streaks carry on only slightly: about 3 points of wOBA. A first version found the opposite, because each streak was also part of the average it was compared with | [FanGraphs](https://blogs.fangraphs.com/the-enigma-my-journey-through-statistical-artifacts-in-pursuit-of-hot-streaks) (second half read in summary) | Results alone say little about what comes next. A hitter's normal must leave out the period being judged |
| An academic study finds a larger hot-hand effect | [Green and Zwiebel](https://www.gsb.stanford.edu/faculty-research/publications/hot-hand-fallacy-cognitive-mistakes-or-equilibrium-adjustments) (summary page only) | The size is disputed |
| Changes in chase and whiff rate can be detected within a season, but checking each one on separate pitches removed almost 90% of them. A 10-point change in a rate near 20% was found 48% of the time with 800 pitches and 81% with 1,600 | [Glazer](https://arxiv.org/html/2510.25961v2) | Most apparent changes are noise, and only large ones can be seen |
| First-half xwOBA predicts second-half wOBA a little (r = 0.41), and better than wOBA does (0.33) | [FanGraphs](https://fantasy.fangraphs.com/the-in-season-predictiveness-of-xwoba/) | The standard to beat later, in S2 |

**What would be new:** comparing a hitter with his own normal, keeping the parts separate so the answer says what changed, and testing the order of changes against shuffled seasons. We found no public study that does all three.

**A caution:** ["Can Midseason Swing Decision Changes Predict Future Performance?"](https://mikeshardballblueprint.substack.com/p/midseason-swing-decision-predict-future-performance) (March 2026) asks a close question. Its test is behind a paywall, so we don't know its answer and can't claim to be first.

## 3. Data
- **2025 only.** `fct_pitches` (Savant) supplies pitches, swings and xwOBA. `fct_plays` (Retrosheet) supplies wOBA, with Saber's own formula. These are the sources Saber already uses.
- **Hitters:** 1,000 or more pitches seen, which is 308 hitters. This leaves out hitters who slumped and lost their jobs, so S1 can't speak for them.
- **Left out:** bunt attempts, automatic balls and strikes, pitchouts, and pitches with no location (0.4%).
- **2026 is not looked at.** S2 needs it unseen. We also skipped articles that analyze 2026 once we noticed them.

## 4. How each part is calculated
Every part compares a hitter with **what other hitters did on the same kind of pitch**. "The same kind" means the same location, count and pitch group (fastball, breaking, offspeed). Location is a 7 by 7 grid, scaled to the hitter's own strike zone and flipped for left-handers so that inside means inside.

Some of these groups hold few pitches, so their averages are shaky. Each is pulled toward the average of a larger group (all pitch types, then a wider area), as if 200 extra pitches had come from there. The fewer pitches a group has, the harder it is pulled. This is called **shrinkage**.

| Part | Calculation | Unit |
|---|---|---|
| **Decisions** | The average run value of what he chose (swing or take), minus the average for the mix of swings and takes other hitters choose on that pitch | runs per 100 pitches |
| **Contact** | Expected misses minus actual misses on his swings, times the average run cost of a miss in that count | runs per 100 pitches |
| **Swing** | Bat speed minus the average for that kind of pitch and count, on swings of 50 mph or more, times the average run value of 1 mph. Swing length is reported beside it but not scored, because a shorter swing trades power for contact | runs per 100 pitches |
| **Luck** (a check, not in the score) | wOBA minus xwOBA | points of wOBA |

- **Approach score:** decisions plus contact plus swing. All are in runs, so nobody has to choose weights.
- **Misses** follow Saber's whiff rule (`context/metrics.md`, decision 17).
- **Run values** average Savant's `run_expectancy_change` over many hitters. A hitter's own hits never enter his score.
- **Exit velocity** is left out, because it is partly a result.

**Keeping his results out of his score.** If a hitter helped set the averages, his own hits would leak into his score. So the hitters used for building are split into five groups, and each group is scored with averages from everyone else. This is called **cross-fitting**. Held-back hitters never help set an average.

**Limits of this method**
- Hitters swing at pitches they see well, so the average value of a swing is a little generous.
- Contact is close to a result, because a miss can be a strikeout. If only contact passes, the report will say so.
- Bat speed also reflects timing, and this adjustment removes only part of that. A drop doesn't prove an injury.

## 5. What "normal" means
**Current form** is a hitter's last 400 pitches, extended to finish the earliest game: about 25 games and 100 plate appearances.

**His normal** is his own play outside that period, pulled toward the league average when there is little of it.

| Used in | His normal comes from |
|---|---|
| Stage 2, explaining the same period | All his other 2025 games, before and after |
| Stage 3, labels | Only games before the current period, and at least 600 pitches of them |

- Stage 1 measures how hard to pull toward the league, separately for each part and for wOBA.
- **Changed Dec 31, 2026, before Stage 2 was run, with the owner's approval:** Stage 2's second test doesn't pull his normal toward the league. Pulling a good hitter's normal down makes all his periods look a little above normal, in approach and wOBA alike. On made-up seasons where nobody changed, that created a false correlation of up to about 0.035. Labels still use the pull. In that test, odd games are also compared with his normal in odd games, and even with even, so the two sides never share a game.
- The league's average for each month is subtracted first, so warm weather doesn't look like improvement.
- **Above or below normal** means a change larger than 80% of the changes that appear when his games are shuffled. So 10% of pure noise is called "above" and 10% "below".
- **Too soon to tell:** fewer than 1,000 pitches so far, or a current period spread over more than 45 days, which suggests time away.

**Known weakness:** with one season, a hitter who starts badly gets a low normal. Earlier seasons would fix this, and they arrive in M8.

**One exception, approved with this plan:** a label uses only that hitter's games from before that day. The league averages behind it use other hitters' whole 2025 season, as wOBA's yearly weights do. In S2, the 2025 averages would be fixed before 2026 is opened, so the exception goes away.

## 6. Choosing the held-back hitters
Half the hitters are set aside, so a pattern that exists only by luck in the first half gets caught.

1. Take the 308 hitters and group them by batting side (left, right, switch) and by pitches seen (low, middle, high).
2. Put the owner's six example hitters in the building half. Their 2025 results are already known to us, so they can't be an unseen check.
3. In each group, sort the rest by a scrambled code made from their player ID and the phrase `s1-approach-2025`. Fill the two halves evenly from that list.

No result is used, and anyone with the data gets the same split. The list stays in `data/studies/approach/`. Scripts filter those hitters out until the end, when all the stages that passed are run on them **once**, with frozen code.

The examples are three slumps and three hot streaks that the owner found with a web search. They are illustrations, not evidence: they were picked because something unusual happened, and the search's figures are unchecked. What it claimed was written down, privately, before any score was calculated. No pass mark depends on them.

## 7. Stages and pass marks
**Correlation (r)** runs from 0 (no relationship) to 1 (perfect). A **95% interval** is the range the true value plausibly lies in. It is found by redrawing the list of hitters at random 2,000 times, keeping each hitter's periods together because they aren't independent.

The marks are our judgment, not industry standards. Before each stage, a **dry run on planted data** shuffles the games, adds an effect of known size, and counts how often the test finds it. If a stage would miss a real effect more than 20% of the time, the owner hears that before it is run on real data.

### Stage 1: is it stable, and can it still move?
A useful score must be steady when a hitter hasn't changed and move when he has. So this stage asks two questions.

| Check | Pass mark |
|---|---|
| **Measured well?** Score each hitter's odd and even games separately over 800 pitches, 400 in each half, and compare | r of at least 0.5 for decisions and for contact, and 0.8 for bat speed |
| **Stable?** Compare each month with the next, for hitters with 200 or more pitches in both. March counts with April | Approach score r of at least 0.4, and higher than wOBA's |
| **Does it move?** Compare the size of month-to-month changes with shuffled games | At least one part moves more than in 98.3% of 1,000 shuffles |

**Changed Dec 31, 2026, before the checks were run, with the owner's approval:** the third mark was 95%. The dry run showed that three chances to pass let chance alone through 15.6% of the time. At 98.3% (5% shared among three parts) it is about 5%.

All three must pass. A part that fails the first check is dropped from the score, and that is logged. **If nothing moves more than chance, the labels can't work and the study ends there.** That would be worth publishing.

### Stage 2: does it explain results it hasn't seen?
The score comes from odd games and wOBA from even games, then the reverse, and the two are averaged. The score never sees the games it is judged on.

| Check | Pass mark |
|---|---|
| **Who** is good? Approach score against wOBA, across hitters | r of at least 0.3, and higher than chase rate and whiff rate combined |
| **When** is he better? Change from his normal in approach against change in wOBA, over separate 400-pitch periods | r of at least 0.10, with the 95% interval above zero |

**Changed Dec 31, 2026, before Stage 2 was run, with the owner's approval:** the second test has two outcomes, pass or **can't tell**. If it misses its mark, the result is "can't tell", not "approach doesn't explain slumps". The mark is still 0.10. The dry run showed why: Stage 1 suggests real changes in approach are under about 0.15 runs per 100 pitches, and at that size the test passes only 2% of the time. The first test still passes or fails.

Both must pass, so "can't tell" doesn't open Stage 3. The second is the one that matters for slumps. Its mark looks low because 100 plate appearances of wOBA are mostly luck, so even a perfect approach score couldn't get near 1. There are about 650 such periods in each half. Splitting each into odd and even games leaves about 52 plate appearances of wOBA on each side, not 100.

Chase rate plus whiff rate is the simple method to beat. If it does as well, Saber should use that instead.

### Stage 3: do labels come in a meaningful order?
Every 100 pitches, each hitter gets a label from the grid below, or "Too soon to tell". A label changes only when the new one appears twice in a row.

| | Approach worse | Approach normal | Approach better |
|---|---|---|---|
| **Results above normal** | Borrowed time | Running hot | Locked in |
| **Results normal** | Slipping | Steady | Building |
| **Results below normal** | Off his game | Tough luck | Turning the corner |

**Main test:** when a hitter is Slipping or Building, results haven't moved yet but approach has. In his next, separate 400 pitches, do results move the way approach pointed? These two labels are used because their results start near normal. After a very good or bad stretch, results drift back toward normal anyway.

**Pass mark:** the share that moves the right way is higher than in 95% of 1,000 seasons with each hitter's games shuffled. Whole games are shuffled, so approach and results from one game stay together and only the order is lost.

**Supporting check, which must point the same way:** across all periods, does a change in approach go with the next period's change in wOBA, after allowing for the current one?

**This stage may not be able to give an answer.** Each half has only about 266 separate pairs of one period and the next. If labels were pure noise, about 16% would be Slipping or Building, which is about 43 pairs. Only a strong effect would show. So there are three outcomes: pass, fail, or **can't tell**, which applies when the dry run shows the test would miss a moderate effect more than half the time. "Can't tell" makes no claim, and S2 would need more seasons.

Before "Tough luck" is used, two other explanations are checked: the quality of the pitchers he faced, and whether xwOBA also fell.

## 8. Limits on trying again
- Each stage has one main test. At most five variations are allowed, and each is logged in `ATTEMPTS.md`.
- Two are named now: current periods of 300 and of 500 pitches. They show whether the answer depends on choosing 400, and can't replace the main result.
- Added Dec 31, 2026, with the owner's approval, before Stage 1 was run: Stage 1's third check again, shuffling whole series instead of single games. A series is a run of games against one team in one ballpark. It shows whether ballparks and opponents could explain a pass, and can't replace the main result.
- After each stage, a fresh AI reviewer tries to disprove it.
- If the held-back hitters disagree with the building half, the held-back result counts.

## 9. What S1 can't show
- **Why** approach changed. Saber has no injury, mechanics or coaching data.
- **Odds** of what comes next. Those need S2, on 2026.
- Anything about pitchers, part-time hitters or other seasons.

## 10. Output
- **Public:** this plan, the code, `ATTEMPTS.md` and `REPORT.md`, with summary results only.
- **Private:** scores, labels and the list of hitters, in `data/studies/approach/`.
- **Tools:** DuckDB, pandas and Altair, all installed. No new packages.
