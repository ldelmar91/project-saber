# project-saber

A local baseball data warehouse you can explore by chatting with an AI agent, backed by tested metrics. It is being built on four public sources (Lahman, Retrosheet, Baseball Savant and FanGraphs), starting with the 2025 season and later extending back to 2015. It's a personal project for learning to build with AI.

- **What and why:** [PROJECT_BRIEF.md](PROJECT_BRIEF.md)
- **How it's designed:** [docs/DESIGN.md](docs/DESIGN.md)
- **Where it stands:** [PROGRESS.md](PROGRESS.md)

## Quick start

Requires [uv](https://docs.astral.sh/uv/) (it installs the right Python for you).

```bash
uv sync                 # create .venv and install dependencies from uv.lock
cp .env.example .env    # add keys later (needed from M4)
uv run saber status     # check settings
uv run saber fetch      # download Retrosheet, Chadwick, FanGraphs and Savant files for 2025 (about 550 MB, 20 minutes)
uv run saber load       # load cached files into DuckDB (download Lahman by hand first: docs/DOWNLOADS.md)
uv run saber transform  # rebuild staging and analytics tables (load also does this)
uv run saber size       # measure each source's download size, load time and database size
uv run saber dashboard  # open the standings, leaders and player lines dashboard
uv run pytest           # run tests
```

## Data and attribution
Raw data is cached locally under `data/` and never committed.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

Season stats will come from the Lahman Baseball Database, published by SABR, and player ID matching from the Chadwick Baseball Bureau's register. Baseball Savant and FanGraphs data is for personal, non-commercial use and is not redistributed here.
