---
name: wrap-session
description: End-of-session wrap-up for project-saber. Summarizes the session, updates PROGRESS.md, runs safety checks and tests, then stops for the owner's OK before committing, pushing and opening or updating a PR. Run it with /wrap-session at the end of a work session.
disable-model-invocation: true
---

# Wrap session

Close out a work session safely and leave a clean handoff for the next one.
Work through the steps in order. **Step 6 is a hard stop:** do not commit, push
or touch GitHub until the owner approves.

## 1. Summarize the session

Review this conversation and the branch's changes (`git status`,
`git diff main...HEAD --stat`, `git diff --stat`, `git log main..HEAD --oneline`).

Write:
- **What we did:** 3 to 5 bullets in plain language. Say what changed and why
  it matters, not which tool did it.
- **Decisions and deviations:** each decision made this session, and anything
  that differs from `PROJECT_BRIEF.md` or `docs/DESIGN.md`. Write "None" if
  there are none.

## 2. Update PROGRESS.md

Read `PROGRESS.md` first and keep its existing format exactly:
- Update the **Status** table if a milestone changed state.
- Add a new entry at the top of **Session log** (newest first) headed
  `### YYYY-MM-DD: <short title>`, with the sections the existing entries use:
  **Done**, **Decisions made**, **Next**, **Open questions**.
- Move finished items from the previous entry's **Next** into this entry's
  **Done**. Carry unfinished items forward into the new **Next**.
- Carry forward open questions that are still open; drop ones we answered
  (and record the answer under **Decisions made**).
- Keep it short: one line per bullet, no more than about 6 bullets per section.

For the date, use the date of the session given in the environment or by git
(`git log -1 --format=%cs`).

## 3. Propose brief or design-doc edits

If a decision changed the plan, draft the matching edit to `PROJECT_BRIEF.md`
(and `docs/DESIGN.md` if it covers the same point). Show it as a before/after
snippet. **Do not apply it yet**; it goes into the step 6 review.
If nothing changed the plan, say so in one line.

## 4. Safety checks and tests

Run these and report each as pass or fail. Fix anything that fails, or flag it
in step 6 if fixing needs the owner's input.

1. **Secrets.** No `.env` or other secret files are staged or untracked-to-be-added
   (`git status --porcelain`). Scan the diff for anything that looks like a key or
   token, for example:
   `git diff main...HEAD; git diff` piped to
   `grep -nEi '(api[_-]?key|secret|token|password|bearer|sk-[a-z0-9])'`.
   Placeholder values in `.env.example` are fine.
2. **Raw data and caches.** Nothing under `data/`, no `*.duckdb` or `*.duckdb.wal`,
   no raw JSON responses, no `__pycache__`, `.venv`, `.pytest_cache` or
   `.ruff_cache`. Check the file list only; never open raw data files.
3. **Gitignore coverage.** Every file about to be committed should be one we
   meant to write. If a file looks like generated output, a local setting
   (for example `.claude/settings.local.json`) or a cache, it should be
   gitignored instead: propose the `.gitignore` line.
4. **Format, lint, tests** (the CLAUDE.md pre-commit gate):
   ```bash
   uv run ruff format . && uv run ruff check . && uv run pytest
   ```
   Report the test count (passed, failed, skipped). Do not run `pytest -m data`
   unless the owner asks; those need a loaded database.
5. **Data review.** If the branch changes anything in `sql/` or a load, run the
   `data-reviewer` agent, unless it already reviewed the final version. Tell it
   what the change is for, not what you concluded. Include its findings, and how
   each was settled, in step 6.

## 5. Make sure we're on a feature branch

Run `git branch --show-current`.
- If it is a feature branch, keep it.
- If it is `main` (or `master`), create one with a short descriptive name such
  as `m1-ingest-schedule` or `docs-wrap-session-skill`:
  `git switch -c <name>`. Uncommitted changes come along with the switch.
- In a Claude Code cloud session the harness may assign a branch name; use
  that one.

## 6. STOP and ask for approval

Show the owner, in this order:
1. The session summary and decisions/deviations (step 1).
2. The PROGRESS.md changes as a diff.
3. Any proposed brief or design-doc edit (step 3).
4. Safety-check and test results (step 4).
5. The branch name, and the exact list of files to commit
   (one per line, with added / modified / deleted).
6. The proposed commit message: a short imperative subject line (under about
   60 characters) and a few bullet lines of body.

Then end with the question on its own line:

**OK to commit these files, push the branch and open (or update) the PR?**

Wait for an explicit yes. If the owner asks for changes, make them and show
this review again.

## 7. After approval: commit, push, PR

1. Apply any approved brief or design-doc edit.
2. Stage only the listed files by name (`git add <file> ...`); never
   `git add -A` or `git add .`.
3. Commit with the approved message.
4. Push: `git push -u origin <branch>`. On a network error, retry up to 4
   times with a short backoff. If the push is rejected because the remote has
   new commits, stop and ask; never force-push.
5. Pull request:
   - Check for an open PR from this branch first. If one exists, update its
     description to cover the new work instead of opening another.
   - Otherwise open one against `main`. Use `gh pr create` / `gh pr edit`; where
     those are unavailable (cloud sessions), use the REST API
     (`gh api repos/{owner}/{repo}/pulls`).
   - Write the description in plain language for a reader who knows data and
     SQL but not this code: **What changed**, **Why**, **How to check it**
     (commands to run), and **Decisions / follow-ups**.
   - **Never merge the PR**, and never enable auto-merge. The owner reviews and
     merges.
6. Report the commit hash and the PR link.

## 8. Handoff line

Finish with exactly one line the owner can paste to start the next session,
naming the next concrete task. Start it with `/start-session` so the next
session syncs and reads PROGRESS.md first, for example:

`/start-session M1 step 2: verify the schedule and boxscore endpoint shapes against cached responses.`
