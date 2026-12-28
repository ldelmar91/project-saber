---
name: ux-review
description: On-demand UX review of the project-saber app by a panel of expert personas (interaction design, data visualization, baseball analysis, accessibility, content, web strategy). Uses the dashboard as real user personas would, then reports ranked findings split into "Streamlit now" and "Website later" in the gitignored ux-reviews/ folder. Read-only. Run it with /ux-review quick, /ux-review thorough or /ux-review tune.
disable-model-invocation: true
hooks:
  PreToolUse:
    - hooks:
        - type: command
          command: uv
          args: ["run", "--no-project", "python", "${CLAUDE_PROJECT_DIR}/.claude/skills/ux-review/guard.py"]
          timeout: 30
          onFailure: block
---

# UX review

Review the app's user experience with a panel of experts, and give the owner ranked
findings to decide on. Nothing in the project changes; the report is the result.

Mode the owner gave: $ARGUMENTS

If that isn't `quick`, `thorough` or `tune`, ask which, with AskUserQuestion:
- **quick:** about 15 minutes. Casual fan and first-time visitor; the interaction
  designer reviews, also applying the data-viz and analyst lenses. About 10 findings.
- **thorough:** about 45 minutes. All four personas plus free exploration; all six
  panelists review in parallel; a merged report with disagreements.
- **tune:** proposes improvements to the panel from the owner's past verdicts.

## Read first
- `.claude/ux-panel/guardrails.md`: the rules for everyone in the run. Follow them.
- `.claude/ux-panel/report-template.md`: the report and finding format.
- The "Decisions made" sections of `PROGRESS.md`.

A hook (`guard.py`, next to this file) checks every tool call until this session ends,
and blocks anything outside the panel's read-only list. If it blocks a call, don't
look for another route. The guard stays on for the rest of the conversation, so tell
the owner at the end that project work needs a new session. This mode is exempt from
CLAUDE.md's "End of every session" rule: don't update `PROGRESS.md`.

The chat (M4) isn't built yet. When it is, add the conversation designer to the panel
and the chat to the explorer's brief, keeping to the question limits in guardrail 2.

## 1. Collect past verdicts
The owner writes verdicts into past reports (`**Your verdict:** accept, ...`). For
every `ux-reviews/*/report.md`, copy each finding with a filled-in verdict that isn't
already in `ux-reviews/decisions.md` into that file, creating it if needed:

```markdown
## <YYYY-MM-DD> <mode> #<n>: <title>
- **Verdict:** accept | reject | defer, <owner's reason>
- **Found by:** <panelists> · **Category:** Streamlit now | Website later
```

Tell the owner how many verdicts you collected and how many findings still have none.
In tune mode, skip to section 5.

## 2. Set up
1. Run `git branch --show-current` and `git log --oneline -1` for the report header.
2. Start the dashboard with `preview_start` and the name `ux-review-dashboard` (port
   8517, so it doesn't collide with the owner's own dashboard on 8501). Check with
   `get_page_text` that it shows a season. If it doesn't load or shows an error (for
   example a missing database), say so and stop. In a git worktree the database lives
   in the main checkout, so the owner may need `SABER_DATA_DIR` set in that worktree's
   `.env`.
3. Make the run folder `ux-reviews/<YYYY-MM-DD>-<mode>/`, adding `-2`, `-3` if it
   exists. Today's date is in your context; never guess it.

## 3. Explore
Start the `ux-explorer` subagent with the run folder, `http://localhost:8517`, the
mode, and the personas: `casual-fan` and `first-time-visitor` for quick; those plus
`fantasy-player` and `stats-analyst` for thorough. When it finishes, read
`evidence.md`. If a persona or goal is missing, say so in the report's "Not reviewed".

## 4. Review
**Quick:** start one `ux-panelist` with `interaction-designer.md` as its profile, the
run folder and the mode.

**Thorough:** start six `ux-panelist` subagents in one message, so they run in
parallel, one per profile in `.claude/ux-panel/panel/`. Then collect their
"Needs another look" requests, merge duplicates, and send them to the explorer
(`SendMessage` to the same explorer, so it keeps its context), at most six in all. It
appends the results to `evidence.md`. Use the results to confirm or drop those
suspected findings yourself; don't restart the panelists.

Then, as the moderator:
1. **Merge** duplicate findings, crediting every panelist who raised one.
2. **Rank** Streamlit-now findings by severity, then by how many personas they hurt;
   Website-later findings by value. Keep about 10 in quick; no limit in thorough, but
   cut anything that doesn't cite evidence.
3. **Disagreements** (thorough): where panelists conflict, give each side in a
   sentence and your view. Don't smooth them over.
4. **Where to fix:** now, and only now, read `src/saber/app/` to fill in "Likely place"
   for each Streamlit-now finding. Name the file and the function or section; don't
   write code.
5. **Write** `report.md` in the run folder in the template's shape, with
   `**Your verdict:** ___` on every finding.

## 5. Tune
Read `ux-reviews/decisions.md` and the panel files (`.claude/ux-panel/`,
`.claude/agents/ux-*.md`, this file). Look for patterns, such as:
- a panelist whose findings are often rejected for the same reason
- findings that repeat a decision already made
- a persona whose goals never surface anything new
- an area the owner keeps accepting findings in, which deserves more attention

You can't edit the panel files in this mode (guardrail 8). Write
`ux-reviews/tune-<YYYY-MM-DD>.md` with, for each proposed change: the pattern and the
verdicts behind it, the file, the exact before and after text, and what it should
change in the next review. End it with a short prompt the owner can paste into a
normal working session to apply the approved changes. With fewer than about ten
verdicts, say there isn't enough evidence yet and propose nothing.

## 6. Hand back
- Stop the dashboard you started (`preview_stop`).
- Tell the owner in a few lines: the mode, the run folder, the top three findings,
  how to record verdicts (fill in `**Your verdict:**` with accept, reject or defer and
  a reason; the next run collects them), and that this conversation stays read-only,
  so building needs a new session.
