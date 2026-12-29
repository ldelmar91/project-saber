-- analytics.season_constants: one season's league averages and weights for wOBA, wRC+, FIP and WAR.
-- Grain: one row per season. Key: season. They apply to every date range and split in it.
-- league_woba and runs_per_plate_appearance are MLB averages; woba_scale turns wOBA into runs.
-- The weights are the value of each way to reach base in wOBA. walk_weight is for unintentional
-- walks only. fip_constant puts FIP on the scale of ERA.
-- runs_per_win is how many runs make a win. stolen_base_runs and caught_stealing_runs (negative)
-- are what each is worth.
-- Source: FanGraphs.
create or replace table analytics.season_constants as
select
    season,
    league_woba,
    woba_scale,
    runs_per_plate_appearance,
    fip_constant,
    walk_weight,
    hit_by_pitch_weight,
    single_weight,
    double_weight,
    triple_weight,
    home_run_weight,
    runs_per_win,
    stolen_base_runs,
    caught_stealing_runs
from staging.fangraphs_constants;
