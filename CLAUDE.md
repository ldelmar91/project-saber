# CLAUDE.md

How to work in this repo. The **what and why** is in `PROJECT_BRIEF.md`, the **how** is in `docs/DESIGN.md`, and the **current state** is in `PROGRESS.md`. Read PROGRESS.md at the start of every session.

## The owner
A Solutions Architect at a CDP who is fluent in SQL and data integration and new to AI-assisted development and Python tooling. Act as a senior engineer: explain new tools and terms the first time they come up, recommend rather than list options, and **ask before big decisions** (new dependencies, schema or layer changes, anything that changes the brief or design doc).

## Commands
```bash
uv sync                      # install / update deps from uv.lock
uv run pytest                # tests (skips @pytest.mark.data tests)
uv run pytest -m data        # tests that need a loaded database
uv run ruff format .         # format
uv run ruff check . --fix    # lint
uv run saber --help          # project CLI (status, backfill, advance, ...)
```
Before committing: `uv run ruff format . && uv run ruff check . && uv run pytest` must pass.
Add dependencies with `uv add <pkg>` (or `uv add --dev <pkg>`), never pip. Commit `uv.lock`.

## Layout
- `src/saber/` Python package; `cli.py` is the `saber` entry point; `config.py` holds settings.
- `sql/{raw,staging,analytics,metrics}/` plain SQL, run in filename order. `metrics/` queries take an `:as_of` parameter.
- `context/` agent context library (markdown). Changes need human approval.
- `tests/` pytest with tiny hand-made fixtures. `evals/` golden set (M5).
- `data/` gitignored raw cache and `saber.duckdb`.

## Hard rules
1. **No future data.** The DB only holds games with `completed_date <= sim_date` (the day the game finished; it differs from `official_date` only for suspended games). Metrics take `as_of` and must reject `as_of > sim_date`. Never call `date.today()` or `datetime.now()`; read the sim clock. (ruff's `DTZ` rules flag naive `now()` and `today()`.)
2. **Never commit or paste raw data.** Nothing from `data/` goes into git, and don't read raw JSON or the DB file into context. Inspect data with small `LIMIT`ed queries or `jq` on one file.
3. **Never commit secrets.** Keys live in `.env` (gitignored); document new vars in `.env.example`.
4. **Idempotent loads.** Loading a date twice gives the same result: delete that date's rows, then insert, in one transaction.
5. **Key games on `game_pk`**, never on (date, teams), because doubleheaders exist.
6. **Be polite to the MLB Stats API:** cache-first, about 1 request per second, backoff on errors, generic User-Agent with no personal details.
7. Agent Tier 2 SQL is read-only, a single `SELECT`, and `analytics.*` only.

## Debugging
- Find the root cause before fixing. For a wrong number, trace back one layer at a time (metrics, analytics, staging, raw, cached file), comparing row counts and one known `game_pk` at each step.
- Usual suspects: doubleheaders, suspended games (`completed_date` vs `official_date`), join fan-out, and `as_of` filters.

## Conventions
- SQL: lowercase keywords, snake_case, one model per file named `NN_<model>.sql`, CTEs over nested subqueries, and a header comment with grain and keys.
- Python 3.13, type hints, small functions, docstrings on public functions. Prefer the standard library; ask before adding a dependency.
- Every metric gets a test. Every bug fix gets a regression test.
- Branches: one task per branch; commit in small steps; open a PR for review. One tool edits files at a time; parallel work uses a git worktree.

## End of every session
Update `PROGRESS.md` (done, next, open questions, decisions) and commit it. If a decision changed, also update the brief or design doc.
