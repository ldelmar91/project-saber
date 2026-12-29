# Cloud storage and compute options

_Research from Dec 15, 2026. **No service is chosen.** Changed Dec 29, 2026: history is loaded locally first, and storage is chosen in M12. Recheck every price and limit first._

## Goal and constraints
- Don't keep many GB of baseball data on the owner's computer.
- Spend **$0 a month if possible, and never more than $5**, including the public chat. One-time fees are fine.
- **No runaway costs.** Prefer services that stop over services that only send an alert.
- **No paying forever to keep the project.** Cancelling any service must not lose data or code.
- Storage stays private, and so does the app until M13: the Savant and FanGraphs data is for private use only. The public site shows only data its sources allow.

## Current leaning
1. **R2 + MotherDuck Lite for the project itself.** It's the cheapest fit and keeps DuckDB and most of the SQL.
2. **Snowflake or Databricks as a time-boxed side experiment**, for the learning. Port one path (Retrosheet plays through to `fct_plays`) instead of the whole warehouse, then decide whether to go further.

## The rule that prevents lock-in
**The files are the project; the warehouse is disposable.** Keep the original downloads plus compressed Parquet copies in R2, with a second copy on an external drive. Keep all SQL in git. Any warehouse can then be deleted and rebuilt from the files, in that service or in local DuckDB for free. Keep the originals because a site may not allow a second download.

## Estimated size
From the [M2 size report](SIZE_REPORT.md), except Parquet, which is still scaled up from 85 of the 2025 season's 195 days.

| | 2025 | 2015–2025 |
|---|---|---|
| Savant as CSV | ~0.5 GB | ~5 GB |
| Savant as Parquet | ~0.1 GB | ~1.2 GB |
| DuckDB database | 0.3 GB | ~3–4 GB |

The database range depends on how much free space the file holds after a rebuild.

## Options

| Option | Cost | Can it run away? | If you stop paying | Work to switch |
|---|---|---|---|---|
| Stay local, compress files | $0 | No | Nothing changes | Small |
| **Cloudflare R2** (files) | Free to 10 GB, then $0.015/GB a month; downloads free | Low risk at this size. Budget alerts only: its hard spending limits didn't appear to cover R2 | Download the files first; downloads are free | Small |
| **MotherDuck Lite** (warehouse) | Free to 10 GB and 10 compute hours a month; then $0.04/GB and $0.60/hour | **Without a card, no bill:** queries slow down after about 20 minutes of compute a day. With a card, there is no spending cap | Rebuild in local DuckDB | Medium |
| **Databricks Free Edition** | $0 | **No:** compute stops for the day, or in extreme cases the month | Inactive accounts may be deleted; rebuild from files | Large: new SQL dialect and loaders |
| Databricks paid | ~$2.80/hour for the smallest SQL warehouse, plus storage | Yes. Its spending controls weren't researched | Rebuild from files | Large |
| **Snowflake** | 30-day trial with $400 of credits, then ~$2/hour for the smallest warehouse and ~$23/TB a month | Can be capped: a resource monitor suspends warehouses at a set quota, but doesn't cover serverless features | Account is suspended and data may be deleted; rebuild from files | Large: new SQL dialect and loaders |
| BigQuery | Free to 10 GB and 1 TB of queries a month; then ~$0.02/GB and $6.25/TB | Not researched | Rebuild from files | Large |
| GitHub Codespaces | Free to 15 GB and 60 hours on 2 cores | Without a card, it stops at the quota | Code is in git; back up the data | Small, but for development only |
| Rented server | ~$7 or more a month | Mostly a flat fee | Back up first | Medium, plus upkeep |

## Guardrails when we start
- Start MotherDuck **without a card**.
- Set an R2 budget alert at about $5.
- Snowflake: during setup, add an account-level resource monitor at 8 credits a month (~$16) with "suspend immediately", set warehouses to shut off after 60 seconds idle, and avoid serverless features. Know the trial's end date: if a card is on file, charges begin then.
- Databricks: use Free Edition, not a paid workspace.
- The Claude API is a separate bill and needs its own monthly limit.

## Project constraints
- Fetch from the owner's computer. Sites often block cloud servers, and we don't work around blocks.
- A remote DuckDB file in R2 is read-only, so something else has to build it.
- `config.py`, `db.py` and `cli.py` assume the database is a local file.
- The planned agent guard (`enable_external_access=false`) may also block MotherDuck. Read-only access needs a new design there.
- During the MVP, keep paths and connections in `config.py` and `db.py`, and avoid extra copies of the pitch data.
- The public Claude connector (M13) needs a small running server that Anthropic's servers can reach over the internet. Prebuilt pages alone can't do that, so look for one free host that can run both it and the live chat.

## Questions to answer after the MVP
1. Which option suits both the history and an eventual public version? Size alone doesn't force a move ([size report](SIZE_REPORT.md)). Savant and FanGraphs data can't simply be shown publicly (design doc §12.16).
2. Does MotherDuck support our DuckDB version (2.0.1 when checked)?
3. Is 20 minutes of compute a day enough for a load and normal use?
4. Can an app on Databricks Free Edition reach the Claude API? It only allows a limited set of sites.
5. Is either side experiment worth turning into the project's main home?

## Sources
- MotherDuck: [pricing](https://motherduck.com/docs/about-motherduck/billing/pricing/), [billing limits](https://motherduck.com/docs/about-motherduck/billing/managing-billing/)
- Cloudflare: [R2 pricing](https://developers.cloudflare.com/r2/pricing), [budget alerts](https://developers.cloudflare.com/billing/manage/budget-alerts/), [spending limits](https://developers.cloudflare.com/billing/manage/spend-management/)
- Databricks: [Free Edition limits](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations), [warehouse usage rates](https://learn.microsoft.com/en-us/azure/databricks/resources/pricing) (Azure docs), [unit price](https://www.flexera.com/blog/finops/databricks-pricing-guide/) (third-party)
- Snowflake: [trial accounts](https://docs.snowflake.com/en/user-guide/admin-trial-account), [resource monitors](https://docs.snowflake.com/en/user-guide/resource-monitors), [pricing guide](https://snowflake.com/pricing/pricing-guide) (undated, so recheck)
- Others: [BigQuery](https://cloud.google.com/bigquery/pricing), [Codespaces](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces), [Hetzner prices](https://www.bitdoze.com/hetzner-cloud-cost-optimized-plans/) (third-party), [DuckDB over S3](https://duckdb.org/docs/stable/guides/network_cloud_storage/duckdb_over_https_or_s3)
