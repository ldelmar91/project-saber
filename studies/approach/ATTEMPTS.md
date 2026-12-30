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
