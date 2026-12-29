-- staging.savant_baserunning: runs a player added by taking extra bases, for a whole season.
-- Grain: one row per season and player. Key: (season, mlb_id). Steals are not included.
-- Source: raw.savant_baserunning.
create or replace table staging.savant_baserunning as
select
    season,
    player_id as mlb_id,
    coalesce(runner_runs_XB, 0) as extra_base_runs
from raw.savant_baserunning;
