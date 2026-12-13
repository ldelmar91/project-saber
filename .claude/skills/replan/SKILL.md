---
name: replan
description: Thought partner for changing project-saber's direction. Explores and challenges a possible change to the plan, works out its impact on goals, milestones, design and finished work, then, after the owner approves the exact text, updates the planning docs together. Run it with /replan, optionally followed by an idea, a concern or the path to a tutor-notes proposal.
disable-model-invocation: true
---

# Replan

<!-- Adapted from OpenSpec's explore skill and BMAD-METHOD's correct-course
     skill (v6.12.4), both MIT. See LICENSE in this folder. -->

Help the owner decide whether the plan should change and, if it should, leave
every planning doc telling the same new story.

Starting point, if the owner gave one: $ARGUMENTS

## Ground rules

- **Thinking is not approval.** Agreeing with an idea or answering a question
  never authorizes an edit. Until step 5, change no files; the one exception is
  a draft the owner asks to save (see "Pausing").
- **Plans only.** This skill edits planning docs, never code, SQL, tests or
  dependencies. Work the new plan needs becomes a next step.
- **Staying the course is always an option.** Deciding not to change anything
  is a good result.
- **The owner decides.** Recommend one option and say why, but keep "you
  decided" separate from "I suggest" and "still open". Silence is not a yes.

## 1. Get the facts

Read these before asking anything:
- `PROJECT_BRIEF.md`, `docs/DESIGN.md` and `CLAUDE.md`
- `PROGRESS.md`: the Status table, the newest entries, and any older entry that
  records a decision this idea would touch
- The code, SQL and tests the idea touches. The docs describe milestones that
  don't exist yet, so check what is actually built.
- The proposal file, if the owner named one. Treat it as a draft: check its
  claims against the files as they are now.

Run `git status` and `gh pr list` too. If uncommitted work or an open PR
touches the planning docs, say so now.

Look up facts yourself. Ask the owner only what they alone know: goals,
priorities, time, appetite for risk, and what has been bothering them.

## 2. Think it through

This is a conversation, not a form. Without a starting point, say in two or
three sentences where the plan stands, then ask what feels off or what they
would like to be different.

- **Find the reason first.** Is it a technical limit, something learned, a
  better idea, less time, or lost interest? A request to change the tool is
  sometimes a request to change the goal.
- **Ask one question at a time,** the one that most affects the answer, and say
  why it matters. Offer your own recommendation when the evidence supports one.
- **Challenge both sides.** Make the best case for the change and the best case
  for the current plan. Name the assumption that would hurt most if wrong.
  Don't agree just to be agreeable.
- **Follow threads.** If an answer changes something settled earlier, go back
  to it. Let the owner wander, park an idea or stop.
- **Connect to what they know.** They are fluent in SQL and data integration.
  Define Python, AI and tooling terms the first time.
- **Suggest a small experiment** when a cheap test would settle the question
  better than more talk. It is a next step, not something to build here.

Move on when the owner can say what should change and why, and not before.
Check that you share the same understanding in two or three sentences.

## 3. Compare the options

Show two to four real options in one short table, always including **keep the
current plan**. The others usually come from this list:
- **Adjust:** change the approach inside the current milestones.
- **Resequence:** do the same work in a different order.
- **Cut or defer:** move scope to the roadmap to protect the rest.
- **Undo:** revert finished work because it makes everything after it simpler.
- **Redirect:** change the goal itself.

For each, give what the owner gains, what it costs (rough hours, against the
brief's time budget), what finished work it wastes, and how hard it is to
reverse. Count only value still to come; time already spent is not a reason to
continue. Recommend one, then ask which one they want.

If they keep the current plan, go to "If nothing changes".

## 4. Write the change proposal

Trace the chosen option through every row before writing:

| Where | Ask |
|---|---|
| Brief: why, goals, non-goals | Does the project still serve its purpose? Does a non-goal become a goal, or the reverse? |
| Brief: definition of done | Can each item still be met and checked? |
| Brief: key decisions, risks | Which rows are now wrong? What new risk appears? |
| Brief: milestones, roadmap | What is added, dropped, moved or reordered? Does each milestone still run end to end? |
| Design doc | Which sections, diagrams, tables and open questions change? |
| `CLAUDE.md` | Do the commands, layout or hard rules still hold? |
| `PROGRESS.md` | Does the Status table, the next step or an open question change? |
| Finished work | What stays, what needs rework, what is thrown away? |
| `README.md`, `context/`, `.claude/skills/` | Does anything describe the old plan? |

If the change weakens a hard rule in `CLAUDE.md` (no future data, no raw data
in git, no secrets, polite API use, read-only agent SQL), say so separately and
plainly. Never fold it into another edit.

Then show the proposal:
1. **Change:** the new direction in one or two sentences.
2. **Why:** what prompted it and the evidence.
3. **Impact:** goals, milestones, finished work and time. Say what is not
   affected too.
4. **Rejected options:** one line each, with the reason.
5. **Exact edits:** for each file, the section with **before** and **after**
   text. Show additions and deletions in full, including the `PROGRESS.md`
   entry.
6. **Next steps:** the code work that follows, smallest useful step first.
7. **Still open:** anything the owner has yet to decide.

**Stop here.** End with this question on its own line:

**OK to make these edits to the planning docs on a new branch?**

Wait for an explicit yes. If the owner approves only part of it, check that the
part still makes sense alone. If they want changes, show the affected edits
again.

## 5. Update the docs

1. **Branch.** If uncommitted work is present, stop and ask what to do with it.
   Otherwise run `git fetch` and create `replan-<topic>` from `origin/main`. If
   the plan was read from a different branch, check that every "before" text
   still matches; if one doesn't, stop and show the difference.
2. **Edit.** Make only the approved edits. If you find another one is needed,
   show it and ask.
3. **Keep history.** Rewrite the brief and design doc so they read as the
   current plan, not as a list of changes. Update their version and date line.
   In the design doc's open questions, strike through and answer as the
   existing entries do. Never rewrite old `PROGRESS.md` entries: add a new one
   at the top in the existing format, with the decision, the reason and the
   rejected options under **Decisions made**.

For dates, use the session's date, not the sim clock.

## 6. Check that it holds together

- Search tracked files for the old direction's names and phrases
  (`git grep -n -i '<term>'`), including other words for the same thing. Fix
  approved files; report the rest. Old `PROGRESS.md` entries are history and
  stay as they are. Code that still follows the old plan belongs in **Next**.
- Read the changed docs from top to bottom. Goals, definition of done,
  milestones, design and status must agree, and links and section references
  must still work.
- Run `uv run ruff format . && uv run ruff check . && uv run pytest`.

Show `git diff`, the check results and anything left over. Then ask:

**OK to commit these files, push the branch and open a PR?**

After a yes, stage the files by name, commit, push and open the PR. Never merge
it. Finish with one line to paste into the next session, starting with
`/start-session` and naming the first next step.

## If nothing changes

Say what was considered and why the plan stands, in a few lines. Offer to
record it in `PROGRESS.md` so the same debate doesn't restart from zero, and
write that entry only if the owner says yes. A replan session that changes
nothing is exempt from CLAUDE.md's "End of every session" rule.

## Pausing

If the owner wants to stop and think, offer to save the discussion to
`tutor-notes/proposal-<topic>.md` (gitignored, on this computer only). Include
what is decided, what is suggested, what is open, and the options so far.
`/replan tutor-notes/proposal-<topic>.md` picks it up again.
