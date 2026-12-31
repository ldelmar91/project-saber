-- game_scores: each scored hitter's decisions, contact and swing in one game (PLAN.md §4).
-- Grain: one row per scored hitter and game. Key: (player_id, game_id).
-- The _runs columns are sums, so any set of games can be added up. For runs per 100 pitches,
-- divide by sum(pitches) and multiply by 100. The approach score is the three added together.
-- For average extra bat speed or swing length, divide by sum(tracked_swings).
create or replace table game_scores as
with pitch_scores as (
    select
        p.*,
        -- What he chose, minus the usual mix of swings and takes on that pitch.
        if(p.is_swing, a.swing_value, a.take_value)
            - (a.swing_rate * a.swing_value + (1 - a.swing_rate) * a.take_value) as decision_runs,
        if(p.is_swing, (a.miss_rate - p.is_miss::integer) * c.miss_cost, 0) as contact_runs,
        p.full_bat_speed - a.bat_speed as extra_bat_speed,
        p.full_swing_length - a.swing_length as extra_swing_length,
        -- A swing with no usable bat speed counts as average.
        if(p.full_bat_speed is null, 0, (p.full_bat_speed - a.bat_speed) * v.runs_per_mph)
            as swing_runs
    from pitches as p
    left join pitch_averages as a
        on a.scored_fold = p.fold
        and a.grid_column = p.grid_column
        and a.grid_row = p.grid_row
        and a.balls_before = p.balls_before
        and a.strikes_before = p.strikes_before
        and a.pitch_group = p.pitch_group
    left join miss_costs as c
        on c.scored_fold = p.fold
        and c.balls_before = p.balls_before
        and c.strikes_before = p.strikes_before
    left join bat_speed_values as v on v.scored_fold = p.fold
    where p.is_scored
)

select
    batter_id as player_id,
    game_id,
    min(game_date) as game_date,
    count(*) as pitches,
    count(*) filter (where is_swing) as swings,
    count(full_bat_speed) as tracked_swings,
    -- A sum skips nulls, which would hide a pitch that couldn't be scored. score.py checks this.
    count(*) filter (
        where decision_runs is null or contact_runs is null or swing_runs is null
    ) as unscored_pitches,
    sum(decision_runs) as decision_runs,
    sum(contact_runs) as contact_runs,
    sum(swing_runs) as swing_runs,
    coalesce(sum(extra_bat_speed), 0) as extra_bat_speed,
    coalesce(sum(extra_swing_length), 0) as extra_swing_length
from pitch_scores
group by batter_id, game_id;
