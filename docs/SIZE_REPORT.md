# M2 size report

_Measured Dec 15, 2026, on the owner's laptop (8 GB of memory, 12 logical processors, 132 GB of free disk). MB means 1,000,000 bytes. **Decided the same day:** the database stays local for the MVP, and cloud hosting is explored before any history is added (design doc §12.7 and §12.15)._

_Changed Dec 29, 2026: history is loaded locally first, without waiting for hosting._

## Summary
A local database looks big enough for 2015–2025: about 6 GB of downloads and a 3–4 GB database file. Queries stay fast. The slow part is rebuilding every table after each load, which grows from about 3–7 seconds to 1.5–3.5 minutes.

## 2025, measured
Run `uv run saber size` to repeat this. It loads everything into a new temporary database and leaves the real one alone.

| Step | Download MB | Seconds | Rows | Database MB |
|---|---:|---:|---:|---:|
| Lahman | 42.2 | 0.5 | 29,251 | 5.5 |
| Retrosheet | 10.0 | 3.5 | 295,661 | 39.1 |
| Chadwick | 68.4 | 2.4 | 528,405 | 66.8 |
| FanGraphs | 8.3 | 0.2 | 2,343 | 1.0 |
| MLB schedule (game IDs only) | 3.3 | 2.0 | 2,460 | 1.3 |
| Savant | 487.8 | 3.8 | 712,528 | 78.9 |
| Staging and analytics tables | – | 3.2 | 2,259,611 | 126.9 |
| **Total** | **619.9** | **15.7** | **3,830,259** | **319.6** |

- This is the second of two runs; the first took 17.2 seconds. Reloading the real database takes longer, about 32 seconds, partly because it deletes the old rows first.
- Database size counts only space in use. The real file is about 341 MB because it also holds free space left by earlier loads.
- Lahman's download covers 1871–2025, and Lahman's people file and the Chadwick Register are loaded whole, so those don't grow with more seasons.
- The old MLB Stats API box scores (407 MB) are cached but unused, so they aren't counted.

## 2015–2025, estimated

| | 2025 | 2015–2025 | How it was estimated |
|---|---:|---:|---|
| Downloads | 0.6 GB | 5.7 GB | 11 times the files that are split by season; Savant is 5.4 GB of it |
| Savant fetch time | 15 min | about 2 h 45 min | 11 times 2025; the other sources add minutes |
| Database, space in use | 0.3 GB | 2.7 GB | simulated |
| Database file | 0.3 GB | 2.8 GB, then 4.0 GB after a second rebuild | simulated |
| Rebuild staging and analytics | 3–7 s | 85 s the first time, 202 s the second | simulated |
| Reload one season of Savant, before the rebuild | not measured alone | 7 s | simulated |
| xwOBA for every batter and season | not measured | 0.1 s | simulated |

**How the simulation worked.** A one-time script copied the 2025 raw rows into ten made-up earlier seasons in a throwaway database, changing the season, dates and game IDs. It then ran the real transforms. The result had 7.8 million pitches and 2.1 million plays, and memory peaked at 2.2 GB.

**What it can't show**
- Every season has 2025's size. 2020 was much shorter and older Savant files lack some newer columns, so real sizes should be a little lower.
- Every season has the same players, so player tables would be larger in reality, though they are small.
- The rebuild was timed twice, with very different results. Treat it as a range.
- Older files may have problems that 2025's don't. This says nothing about data quality.

## Recommendation
_Written before the decision above, which differs on point 2: the history waits for the cloud exploration._

1. **Keep the database local.** Downloads and database together come to about 10 GB, well within the free disk space. Size gives no reason to move to a cloud service.
2. **Go back to 2015 as planned, after the MVP.** Nothing here calls for a shorter lookback.
3. **Before adding seasons, let `saber load` take several seasons and rebuild once at the end.** It currently rebuilds after every season, so loading 11 one at a time would repeat the slowest step 11 times.
4. **Leave full rebuilds alone for now.** A few minutes is fine for something run occasionally. Rebuilding only the changed season is the next step if it becomes annoying.
