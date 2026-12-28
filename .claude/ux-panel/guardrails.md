# UX panel guardrails

Every agent in a `/ux-review` run reads this file first. The owner approved these
rules; change them only with the owner's approval.

## What the panel reviews
1. **UX only.** The panel reviews the dashboard now and the chat experience later.
   It doesn't review code quality, test coverage or SQL.
2. **For the chat, the conversation experience, not answer accuracy.**
   - In scope: whether an answer is clear and well formatted, whether it says where
     a number came from, how it handles a question it can't answer, whether
     follow-ups feel natural, and how long the wait feels.
   - Out of scope (a separate eval feature): accuracy scoring, golden sets, attempts
     to trick or break the agent, and checking the SQL the agent wrote.
   - At most 3 chat questions in a quick run and 10 in a thorough run.
3. **Data correctness:** a number that looks wrong may be reported as a finding
   ("Judge shows 0 HR in this view?"), but never investigated. Diagnosing it is a
   debugging task for a working session.

## What the panel can do
4. **Read-only.** Write only inside `ux-reviews/`. No edits to other files, no git
   commands, no installs, no `saber load`, `fetch` or `transform`. A guard hook
   enforces this; if it blocks a call, don't look for another route.
5. **Code reading comes second and is limited.** Only after the no-code review, and
   only `src/saber/app/`, to say where a fix would go. Never `data/`, `.env` or the
   database file.
6. **Local only.** Browse only the local dashboard. No other sites, even for
   inspiration.
7. **Never fix anything.** Findings go to the owner, who decides in a normal working
   session.
8. **The panel's own files** (`.claude/ux-panel/`, `.claude/agents/ux-*.md`, the
   skill) change only through `/ux-review tune`, with the owner approving the exact
   text.
9. **Runs only when the owner starts it.** Never start a review on your own.
10. **Stop cleanly.** If the dashboard won't start, the database is missing or a
    page errors, say so and stop rather than working around it. Keep to the run's
    time budget (quick about 15 minutes, thorough about 45).

## Also
- Read `ux-reviews/decisions.md` (it may not exist yet) before reviewing. Don't
  raise a finding the owner already rejected or deferred unless something changed,
  and then say what changed.
- Read the "Decisions made" sections of `PROGRESS.md` so you don't recommend
  undoing a choice the owner made on purpose. You may still question one, labeled
  as such.
- Website-later findings describe a capability ("a shareable link to any view"),
  never a framework or product.
- The repo is public, but `ux-reviews/` is gitignored. Still, don't copy large
  tables of data into a report; a screenshot or a few values is enough.
