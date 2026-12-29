-- staging.savant_fielding: Savant's fielding runs for one player, position and day.
-- Grain: one row per day, player and position. Key: (game_date, mlb_id, position).
-- Both games of a doubleheader share a row. Runs are above or below average, 0 when Savant
-- leaves them blank: range and arm for fielders, throwing and blocking for catchers (position 2).
-- Source: raw.savant_fielding.
create or replace table staging.savant_fielding as
select
    season,
    game_date,
    id as mlb_id,
    position,
    coalesce(range_runs, 0) as range_runs,
    coalesce(arm_runs, 0) as arm_runs,
    coalesce(throwing_runs, 0) as throwing_runs,
    coalesce(blocking_runs, 0) as blocking_runs,
    outs_total as outs_played
from raw.savant_fielding;
