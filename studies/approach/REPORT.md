# Report: does a hitter's approach explain his slumps?

_S1, on the 2025 season. Finished Dec 31, 2026. The method is in [PLAN.md](PLAN.md) and every run is in [ATTEMPTS.md](ATTEMPTS.md)._

## The answer
**We couldn't show it with one season.** We can measure a hitter's approach well, and better approach goes with better results. But in 2025's data we found no sign that a change in approach explains a slump, and one season is too short for that test to settle it.

| Question | Answer |
|---|---|
| Can approach be measured? | **Yes.** It is much steadier than results |
| Does it change during a season? | **Bat speed does,** by a little. We detected no change in decisions or contact |
| Do hitters with a better approach get better results? | **Somewhat,** but less than we required in advance |
| When a hitter's approach changes, do his results change? | **Can't tell** from one season |
| Do labels such as "Slipping" come in a meaningful order? | **Not tested,** because the stage before it didn't pass |

## What we measured
The approach score adds three parts, all in runs per 100 pitches. Each compares a hitter with what others did on the same kind of pitch: the same location, count and pitch group.
- **Decisions:** the value of swinging or taking, whatever happened next.
- **Contact:** misses compared with the misses expected on those swings.
- **Swing:** bat speed compared with the average for that kind of pitch.

A hitter's own hits never enter his score. Pitches come from Baseball Savant. Results are wOBA, which Saber calculates from Retrosheet plays with FanGraphs' weights.

**Who:** the 308 hitters who saw 1,000 or more pitches. Half were set aside before any score was calculated.

## Results against the marks
The marks were set before each stage was run. **r** is a correlation, from 0 (no relationship) to 1 (perfect). Brackets hold 95% intervals.

### Stage 1: is it stable, and can it still move? Passed, in both halves

| Check | Mark | Building half | Held-back half |
|---|---|---|---|
| Decisions, odd against even games | r of 0.5 | 0.66 (0.57 to 0.74) | 0.66 (0.57 to 0.72) |
| Contact, odd against even games | r of 0.5 | 0.63 (0.56 to 0.70) | 0.74 (0.66 to 0.80) |
| Bat speed, odd against even games | r of 0.8 | 0.98 (0.98 to 0.99) | 0.98 (0.97 to 0.99) |
| Approach score, one month to the next | r of 0.4, and above wOBA's | 0.45, against 0.20 | 0.59, against 0.10 |
| Any part moves more than chance | above 98.3% of shuffles | swing 100% | swing 100% |

Decisions beat 69% and 77% of shuffles, and contact 25% and 69%, so neither passed the last check.

In the building half, the movement in bat speed was small (about 0.3 mph a month), came from some hitters and not all, and faded within about 25 games. Those three details come from tests chosen after seeing the result, and weren't checked on the held-back half.

### Stage 2: does it explain results it hasn't seen? Did not pass
Building half only. Approach comes from odd games and wOBA from even games, then the reverse.

| Test | Mark | Result | |
|---|---|---|---|
| Who is good? | r of 0.3, and above chase and whiff rate together | 0.225 (0.098 to 0.340), against 0.227 | **Fail** |
| When is he better? | r of 0.10, with the interval above zero | 0.009 (-0.059 to 0.080) | **Can't tell** |

- **"Who" is a real link that fell short.** After allowing for luck, the true link is about 0.47, somewhere between 0.24 and 0.70.
- **"When" had almost nothing to work with.** A trial on planted data showed the test would find a realistic change 2% of the time. That is why its outcome was "can't tell" and not "fail", a change made before it was run.

### Stage 3: labels. Not run
The plan needed both Stage 2 tests to pass.

## How many tries it took
- **Main tests:** each ran once on the building half. Stage 1's also ran once on the held-back half.
- **Variations:** three of five allowed in Stage 1, and two of five in Stage 2. None changed a verdict.
- **Changes to the plan:** four, each before the stage it affected and approved by the owner. Stage 1 got a stricter mark for movement and an extra variation. Stage 2's second test got the "can't tell" outcome and a simpler definition of a hitter's normal.

## The strongest objections
A fresh AI reviewer tried to disprove each stage. It found no bug. Its best points:
1. **The combined score wasn't shown to move.** Only bat speed was, so "approach changed" isn't something we can say about a hitter yet.
2. **The 0.3 mark was close to a coin flip.** Half a season of wOBA is so noisy that a score with exactly the right run values would pass 44% of the time. We keep the fail, because the mark was set in advance.
3. **Contact may be charged too heavily.** Hitters who make more contact get less from each ball they touch. No other weighting we tried reached 0.3 either.

## Limits
- One season, and only regular hitters. Those who slumped and lost their jobs are left out.
- A hitter's normal comes from the same season, so a bad start gives him a low one.
- We don't know why anyone's bat speed changed. Saber has no injury or coaching data.
- The individual pitchers a hitter faced weren't adjusted for.
- An article from March 2026 asks a close question behind a paywall, so we can't claim to be first.

## What comes next
The "when" question needs more seasons, which arrive in M8. Savant has no bat speed for the older ones, so there it can be asked only of decisions and contact. Any new weights would have to be tested on data we haven't used.
