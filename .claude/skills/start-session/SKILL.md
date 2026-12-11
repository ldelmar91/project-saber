---
name: start-session
description: Start-of-session check-in for project-saber. Checks for uncommitted work, confirms the branch, pulls the latest from GitHub, summarizes what changed since last time, and reads PROGRESS.md to set up the next task. Run it with /start-session at the start of a work session; optionally paste the handoff line from /wrap-session after it.
disable-model-invocation: true
---

# Start session

Get the local copy up to date safely and get the owner back up to speed.
Work through the steps in order. This is the opening counterpart to
`/wrap-session`.

If the owner passed text after the command (usually the handoff line from the
last `/wrap-session`), treat it as the proposed task for this session:
$ARGUMENTS

## 1. Where are we?

Run and note the results:
```bash
git branch --show-current
git status --short
git remote -v
```
Say in one line whether this looks like a **local session** (the owner's own
clone) or a **cloud session** (a fresh clone in a temporary container). In a
cloud session the clone was just made, so the pull in step 4 is usually a
no-op; still run the steps.

## 2. Protect uncommitted work

If `git status --short` shows any modified, staged or untracked files:
- **Stop before pulling.** List the files and ask the owner what to do:
  commit them, stash them (`git stash push -m "<note>"`), or leave them and
  skip the pull.
- Never discard changes (`git checkout -- .`, `git restore`, `git reset --hard`,
  `git clean`) unless the owner explicitly asks.

If the tree is clean, say so and continue.

## 3. Check the branch

Run `git fetch origin --prune`, then decide:
- **On `main`:** fine, continue.
- **On a feature branch:** check whether its PR has already merged
  (`git branch -r --merged origin/main` lists `origin/<branch>`, or the PR shows
  as merged on GitHub). If it merged, suggest switching to `main`
  (`git switch main`) and starting a new branch for new work. Ask before
  switching.
- **Branch has no upstream** (`git rev-parse --abbrev-ref @{u}` fails): it was
  never pushed. Say so and skip the pull for this branch.

## 4. Pull

Record where we are, then pull fast-forward only:
```bash
git rev-parse HEAD        # remember this as <before>
git pull --ff-only
```
- `--ff-only` refuses to create a merge commit. If it fails because local and
  GitHub have both moved (diverged), **stop and explain**; do not merge,
  rebase or force anything without the owner's OK.
- If it says "Already up to date", note that and skip to step 6.

## 5. Summarize what changed

Show what came down since `<before>`, in plain language for a reader who knows
data and SQL but is new to this codebase:
```bash
git log --oneline <before>..HEAD
git diff --stat <before>..HEAD
```
- 3 to 6 bullets: what changed and why it matters (for example "added the
  staging model for games", "new rule about the sim clock in CLAUDE.md").
- Call out changes to `CLAUDE.md`, `PROJECT_BRIEF.md`, `docs/DESIGN.md` or
  `context/`, since those change how we work.
- If `pyproject.toml` or `uv.lock` changed, run `uv sync` and say which
  dependencies were added or removed.

Do not open files under `data/` or any `*.duckdb` file.

## 6. Read PROGRESS.md and set the task

Read `PROGRESS.md` (CLAUDE.md requires this every session) and report:
- **Status:** the current milestone and its state, from the Status table.
- **Next:** the top items from the newest session entry's **Next** list.
- **Open questions:** any still open, especially ones that block the next task.

If the owner passed a handoff line, check it against **Next** and point out any
mismatch.

## 7. Quick health check (optional)

If this is a local session and the owner wants to confirm the setup works, run:
```bash
uv run pytest
```
Report passed, failed and skipped counts. Skip this in cloud sessions unless
asked.

## 8. Propose the plan

End with:
1. A one-paragraph "where we are" summary.
2. The proposed task for this session (from the handoff line or **Next**),
   with 2 to 4 concrete first steps.
3. On its own line: **Start on this, or work on something else?**

Do not start editing project files until the owner answers.
