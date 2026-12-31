---
name: study
description: Run one step of an original analysis study for project-saber under the rules in design doc §10 "Studies". Covers the written plan, one stage of analysis at a time, the check on held-back players, a skeptical review by a fresh agent, and the public report. Run it with /study, followed by the study's name and optionally a step, such as "/study approach stage 1".
disable-model-invocation: true
---

# Study

Answer one research question in a way that would survive a skeptic. The main
risk is finding a pattern in noise, and most rules here exist to prevent that.

Study and step, if the owner gave them: $ARGUMENTS

## Ground rules

- **Plan first.** No score or result is calculated until the owner has approved
  `PLAN.md`, including its pass marks. Before approval, only count rows and
  check for blanks.
- **Pass marks don't move.** A mark can change only before its stage has been
  run on real data, and only with the owner's yes.
- **Log every attempt,** failures included, in `ATTEMPTS.md`, in the same
  session as the run. Never delete or rewrite an entry.
- **Leave the held-back players alone.** Scripts filter them out. They are
  opened once, at the end, with frozen code.
- **One stage at a time.** Stop for the owner after each.
- **A failed stage is a finding.** Report it as plainly as a pass, and don't
  look for a new angle that passes.
- **Explain as you go.** The owner is fluent in SQL and new to data science.
  Define each idea in a sentence the first time it comes up.

`CLAUDE.md`'s hard rules still apply, especially one named source per stat.

## Where things go

| Public, in git: `studies/<name>/` | Private: `data/studies/<name>/` |
|---|---|
| `PLAN.md`, `ATTEMPTS.md`, `REPORT.md` | Scores, labels and anything per player |
| `.sql` files and `.py` scripts | The list of held-back players |
| `.png` charts of summary results | Query output, working charts, review notes |

- `tests/test_studies.py` fails on any other file type under `studies/`. That
  includes notebooks, and Altair's HTML, JSON and SVG, which carry their data
  inside the file. Never loosen the test to get a file in.
- The test can't read meaning. Before each commit, check that no table, chart,
  comment or log entry shows one player's results.
- Open `data/saber.duckdb` read-only. Put working tables in a separate DuckDB
  file under `data/studies/<name>/`.
- Use DuckDB, pandas and Altair. Try SQL first. scikit-learn, or any other new
  package, needs the owner's approval and its own dependency group.

## Steps

Read design doc §10 "Studies", then the study's `PLAN.md` and `ATTEMPTS.md` if
they exist. Say which step comes next, then do only that step.

### 1. Plan
Read earlier research first. Keep what you read apart from what you only saw in
a search excerpt or behind a paywall. Then write `PLAN.md`:
- the question, what is already known, and what would be new
- how each number is calculated, and from which source
- who is included, and what counts as normal
- how the held-back players are chosen, using nothing about their results
- each stage: one main test, its pass mark, and the simpler method it must beat
- what the data can't show

**Stop. The owner approves the plan before anything is calculated.**

### 2. Run a stage
1. Check that the plan is approved and the stage before it passed.
2. Write the code. Test it on made-up rows with a known answer.
3. **Dry run on planted data:** shuffle the real games so any true pattern is
   gone, add an effect of known size, and see how often the test finds it. If
   it would usually miss a real effect, tell the owner before going on.
4. Run the main test once and log it. Then run only the variations the plan
   allows, and log each one.
5. Have it reviewed (step 3).
6. Report the result against its pass mark, what surprised you, and how many
   attempts it took.

**Stop. The owner decides whether to go on.**

### 3. Review
Start a fresh agent that hasn't seen this conversation. Give it the plan, the
code, the attempt log and the claimed result, and ask it to prove the result
wrong. It looks for:
- results leaking into the score, or later data into an earlier date
- held-back players used too early
- overlapping periods counted as separate evidence
- a simpler explanation, such as playing time, opponents, ballpark or the
  calendar
- attempts missing from the log

It writes only to `data/studies/<name>/`. Show the owner every objection and
how it was settled, including the ones you disagree with.

### 4. Open the held-back players
Do this once, after the last stage that passed, with the owner's yes. Commit
the code first, so the log can name the exact version. Run every main test with
nothing changed. If the result differs from the first half, the held-back
result is the one that counts.

### 5. Report
Write `REPORT.md`: the answer first, then the method, every pass mark with its
result, the number of attempts, what failed, the reviewer's strongest objection
and the limits. Summary results only.

Saber uses only what passed. Adding a stat, a label or a glossary entry is a
separate change that needs the owner's approval.
