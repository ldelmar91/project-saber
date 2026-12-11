# project-saber

A local baseball analytics platform that replays the 2025 MLB season one day at a time and answers questions through tested metrics and a chat agent. It's a personal project for learning to build with AI.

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
Raw data is cached locally under `data/` and never committed. MLB data is used under MLBAM's individual, non-commercial, non-bulk terms. Lahman data (when added) is CC BY-SA 3.0.
