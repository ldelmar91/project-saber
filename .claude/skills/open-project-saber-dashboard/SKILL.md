---
name: open-project-saber-dashboard
description: Start the project-saber Streamlit dashboard and open it in the Claude app's browser pane, ready to use. Reuses a dashboard that is already running on port 8501. Run it with /open-project-saber-dashboard, optionally followed by a tab to open (standings, leaders, teams, players, ask, glossary) or "restart" to start a fresh server after code changes.
disable-model-invocation: true
---

# Open Project Saber Dashboard

Get the dashboard on screen in the browser pane as fast as possible, then hand
it to the owner. Keep messages short: this is a launcher, not a review.

Arguments (optional, any order): a tab name (`standings`, `leaders`, `teams`,
`players`, `ask`, `glossary`) and/or `restart`.

## 1. Is a dashboard already running?

```bash
curl -s -m 3 http://localhost:8501/_stcore/health
```

- Prints `ok`: a dashboard is already up (started earlier by this skill, the
  preview tools, or `uv run saber dashboard` in a terminal). Go to step 2a.
- Prints nothing: nothing is running. Go to step 2b.

## 2. Open it

**2a. Already running.**
- If the owner passed `restart`: call `mcp__Claude_Browser__preview_list`. If
  it lists the `dashboard` server, stop it with `preview_stop` and go to 2b.
  If it doesn't, the server was started in a terminal: tell the owner to stop
  it there (Ctrl+C) and run `/open-project-saber-dashboard` again, then stop.
- Otherwise open it as it is:
  `mcp__Claude_Browser__preview_start` with `{url: "http://localhost:8501"}`.

**2b. Not running.** Start it from `.claude/launch.json`:
`mcp__Claude_Browser__preview_start` with `{name: "dashboard"}`.
That runs `uv run saber dashboard --no-browser` (headless, so Streamlit's
first-run email prompt never appears) and opens a tab at port 8501.
If it fails, read `preview_logs` for the server and report the error in one
or two lines. The usual cause is a missing database (`data/saber.duckdb`):
the fix is `uv run saber load`. Don't attempt the fix without asking.

## 3. Wait for the page

The first load takes 10 to 30 seconds (Python imports and the first queries).
Use `mcp__Claude_Browser__find` with query `Standings` every few seconds
(`computer` `wait` of 3 to 5 seconds in between), for up to about 45 seconds.
A blank page with only "Stop" and "Deploy" in the header just means it's
still loading. If the tabs never appear, check `preview_logs` with
`level: "error"` and report what it says.

## 4. Open the requested tab (if any)

The page has two top tabs, Ask (open first) and Explore. Standings, Leaders,
Teams, Players and Glossary are buttons in a row under Explore. If the owner
named one, `find` the Explore tab and click it with `computer` `left_click` by
`ref`, then `find` the named button and click it the same way. For `ask`, the
Ask tab is already open.

## 5. Show it

Call `mcp__ccd_view__show_pane` with `{pane: "preview"}` (load it with
ToolSearch `select:mcp__ccd_view__show_pane` if it isn't loaded) so the pane is
in front.

## 6. Report in two or three lines

- That it's open, and whether it was already running or freshly started.
- If the Ask tab shows the "No ANTHROPIC_API_KEY" warning, say that the key in
  `.env` is missing or the server started before the key was added, and that
  `/open-project-saber-dashboard restart` fixes the second case.
- How to stop it: ask Claude to stop the dashboard (`preview_stop`), or Ctrl+C
  in the terminal if it was started there.

Leave the server running when the skill ends. Don't take screenshots, test the
page or ask questions in the Ask tab: the owner drives from here. Each Ask
question calls the Anthropic API and costs money, so never send one yourself.
