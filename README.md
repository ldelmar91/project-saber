# Project Saber

Ask questions about the 2025 MLB season in plain English and see exactly how each answer was found. Saber is a local baseball data warehouse built from four public sources, with a dashboard and an AI agent that answers from tested metrics and read-only SQL.

It's a personal project for learning to build with AI.

![The Ask tab answering "Which team hit the most grand slams?" with a table that keeps the four teams tied for fifth](docs/images/ask.png)

Every answer opens to show the steps behind it. For this one, the agent wrote this query:

```sql
with latest as (select max(season) as season from analytics.season_sources),
slams as (
  select p.season, p.batting_team_id as team_id, sum(p.home_runs) as grand_slams
  from analytics.fct_plays p join latest on p.season = latest.season
  where p.bases_before = '123'
  group by p.season, p.batting_team_id
)
select s.season, t.team_name, t.bbref_team_id as team_code, s.grand_slams
from slams s join analytics.dim_teams t on t.season = s.season and t.team_id = s.team_id
qualify rank() over (order by s.grand_slams desc) <= 5
order by s.grand_slams desc, t.team_name
```

## What you can do
- **Ask:** chat with the agent about standings, players, teams, plays and pitches, and ask follow-up questions. It names its source, states its assumptions, and says so when the data can't answer.
- **Explore:** browse standings, leaderboards, teams and players for the season or any dates in it.
- **Glossary:** look up what each stat means, what counts as good, and where it comes from.

![The Explore tab showing the 2025 home run leaders](docs/images/explore.png)

## How it works

```mermaid
flowchart TD
    A["Lahman, Retrosheet,<br/>Baseball Savant, FanGraphs"] --> B["Local file cache"]
    B --> C["DuckDB: raw, staging,<br/>then analytics tables"]
    C --> D["Tested metric queries"]
    D --> E["Dashboard"]
    D --> F["AI agent"]
    C -->|"read-only SQL"| F
    G["Context library: definitions,<br/>rules and examples"] --> F
```

- **The warehouse** is one [DuckDB](https://duckdb.org) file, built by plain SQL. It holds 2,430 games, about 189,000 plays and 712,528 pitches, with players and games matched across the sources.
- **The agent tries tested metrics first.** If none fits, it writes its own SQL, which can only be a single `select` on the analytics tables.
- **The [context library](context/README.md)** tells the agent what each stat means, which minimums apply and how the tables join. Improving answers usually means editing those files, not code.

## How the answers are checked
- **One source per stat.** Where sources overlap, one gives the answer and the others check it. For example, Retrosheet's game totals must match Lahman's season totals.
- **Calculated stats are compared with published ones.** Saber works out its own WAR, wRC+, FIP and other advanced stats, and tests keep them close to FanGraphs' 2025 values.
- **The agent takes a test.** It answers 18 questions three times each, including three "trap" questions where the obvious query misleads. Code checks the facts against reference SQL, and an AI judge checks the rest. The project owner graded one answer to each question, and the judge agreed on all 18 after the trap rules were clarified.

Three models took the test on Dec 28, 2026, once each:

| | Sonnet 5.6 (used) | Sonnet 5.5 | Haiku 5.5 |
|---|---|---|---|
| Questions passed (2 of 3 answers right) | 18 of 18 | 18 of 18 | 18 of 18 |
| Answers right | 54 of 54 | 54 of 54 | 51 of 54 |
| Style checks met | 94% | 98% | 90% |
| Cost of all 54 answers | $1.31 | $1.19 | $0.11 |

The scores alone don't tell the whole story. The test checks an answer's main facts, not every supporting number. Reading all 162 answers turned up one wrong number from Sonnet 5.6, a few small slips from Sonnet 5.5, and more serious mistakes from Haiku, including an invented wild card story. So check any number that matters to you: the steps under each answer are there for that.

## Run it yourself

You need [uv](https://docs.astral.sh/uv/) (it installs the right Python for you), about 2 GB of free disk, and an hour or more, mostly for downloads.

**Before downloading, read each source's terms.** MLB's terms prohibit automated scripts, and FanGraphs supports only its members' export. The scripts here were written for one person's private, low-volume use: they pause between requests and stop if a site blocks them. Whether to run them is your decision. [docs/DOWNLOADS.md](docs/DOWNLOADS.md) also describes the downloads by hand.

1. Install the project:
   ```bash
   git clone https://github.com/ldelmar91/project-saber.git
   cd project-saber
   uv sync
   cp .env.example .env
   ```
2. Download the Lahman CSV files by hand into `data/raw/lahman/`, following [docs/DOWNLOADS.md](docs/DOWNLOADS.md).
3. Download the other sources (about 560 MB and 45 minutes). If it stops, run it again to resume:
   ```bash
   uv run saber fetch
   ```
4. Download the MLB schedule, which matches pitches to games. For now this also downloads about 407 MB of box scores that nothing uses:
   ```bash
   uv run saber backfill
   ```
5. Build the database and open the app:
   ```bash
   uv run saber load
   uv run saber dashboard
   ```

**To use the Ask tab,** add an `ANTHROPIC_API_KEY` to `.env`. It's billed to your Anthropic Console account, so set a spend limit there. A question costs about 2 cents. The first question, or the first after about 5 minutes without one, costs roughly 11 cents more, because the agent's instructions have to be cached again. Explore needs no key.

Other commands:

| Command | What it does |
|---|---|
| `uv run saber status` | Shows settings and the season's dates |
| `uv run saber transform` | Rebuilds the staging and analytics tables |
| `uv run saber ratings` | Prints the answers you rated in the Ask tab, with your reasons and their SQL |
| `uv run pytest` | Runs the tests |
| `uv run pytest -m data` | Runs the checks that need the loaded database |
| `uv run saber eval` | Describes the agent's test; add `--yes` to run it, which spends API money (the judge needs Claude Code). `--connector` asks through the Claude connector on your Claude plan instead |

## Limits
- Only the 2025 regular season is loaded: no postseason, no career totals and no live games.
- It doesn't predict anything.
- It runs on your own computer. There is no hosted version.
- The agent can make mistakes, as the test above shows.

## Data and credits
No raw data is in this repo. Downloads stay in `data/`, which git ignores.

> The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

- **Season stats:** the [Lahman Baseball Database](https://sabr.org/lahman-database/), copyright SABR, licensed under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
- **Player ID matching:** the [Chadwick Baseball Bureau's register](https://github.com/chadwickbureau/register), under the [Open Data Commons Attribution License](https://opendatacommons.org/licenses/by/1-0/).
- **Pitch and batted-ball tracking:** Statcast, via [Baseball Savant](https://baseballsavant.mlb.com). Private, non-commercial use only.
- **Constants, park factors and published values to check against:** [FanGraphs](https://www.fangraphs.com). Private use only.

This project isn't affiliated with or endorsed by MLB or any of these sources.

## Find your way around
- [PROJECT_BRIEF.md](PROJECT_BRIEF.md): what this is for, and the key decisions
- [docs/DESIGN.md](docs/DESIGN.md): how it's built
- [docs/CONNECTOR_TRIAL.md](docs/CONNECTOR_TRIAL.md): how well Claude answers with Saber's tools in its own app
- [docs/WAR_STUDY.md](docs/WAR_STUDY.md): how Saber's WAR compares with FanGraphs'
- [context/](context/README.md): what the agent reads
- [PROGRESS.md](PROGRESS.md): the work log, newest first
- [CLAUDE.md](CLAUDE.md): working rules for AI coding sessions
