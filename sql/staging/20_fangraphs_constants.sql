-- staging.fangraphs_constants: one season's league averages and weights for wOBA, wRC+ and FIP.
-- Grain: one row per season. Key: season. Source: raw.fangraphs_constants.
create or replace table staging.fangraphs_constants as
select
    season,
    wOBA as league_woba,
    wOBAScale as woba_scale,
    "R/PA" as runs_per_plate_appearance,
    cFIP as fip_constant,
    wBB as walk_weight,
    wHBP as hit_by_pitch_weight,
    w1B as single_weight,
    w2B as double_weight,
    w3B as triple_weight,
    wHR as home_run_weight
from raw.fangraphs_constants;
