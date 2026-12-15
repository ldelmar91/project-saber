# project-saber

A local baseball data warehouse you can explore by chatting with an AI agent, backed by tested metrics. It is being built on Retrosheet game data, starting with 2025 and extending back toward 1961. It's a personal project for learning to build with AI.

- **What and why:** [PROJECT_BRIEF.md](PROJECT_BRIEF.md)
- **How it's designed:** [docs/DESIGN.md](docs/DESIGN.md)
- **Where it stands:** [PROGRESS.md](PROGRESS.md)

## Quick start

Requires [uv](https://docs.astral.sh/uv/) (it installs the right Python for you).

```bash
uv sync                 # create .venv and install dependencies from uv.lock
cp .env.example .env    # add keys later (needed from M4)
uv run saber status     # check settings
uv run pytest           # run tests
```

## Data and attribution
Raw data is cached locally under `data/` and never committed.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

MLB Stats API data is used only to check the 2025 totals, under MLBAM's individual, non-commercial, non-bulk terms.
