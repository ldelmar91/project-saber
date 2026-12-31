-- pitch_averages: what other hitters do, and what it is worth, on each kind of pitch.
-- Grain: one row per fold being scored and kind of pitch.
-- Key: (scored_fold, grid_column, grid_row, balls_before, strikes_before, pitch_group).
-- For a fold, "other hitters" are everyone outside it, and never a held-back hitter.

-- Shrinkage: pull an average toward a larger group's, as if 200 more pitches had come from there.
create or replace macro shrink(total, n, larger_group) as
    (total + 200 * larger_group) / (n + 200);

create or replace table pitch_averages as
with folds as (
    select distinct fold as scored_fold from pitches where is_scored
),

-- Every kind of pitch, so that one no other hitter saw still gets its larger group's average.
kinds as (
    select
        *,
        -- The wider area: 0 is the middle of the zone, 1 the rest of the zone, 2 just outside it
        -- and 3 everything farther out.
        greatest(abs(grid_column - 4), abs(grid_row - 4)) as ring
    from range(1, 8) as c (grid_column)
    cross join range(1, 8) as r (grid_row)
    cross join range(0, 4) as b (balls_before)
    cross join range(0, 3) as s (strikes_before)
    cross join (values ('fastball'), ('breaking'), ('offspeed'), ('other')) as g (pitch_group)
),

sums_by_fold as (
    select
        fold,
        grid_column,
        grid_row,
        balls_before,
        strikes_before,
        pitch_group,
        m.measure,
        sum(m.value) as total,
        count(m.value) as n
    from pitches
    -- One row per thing being averaged. A null isn't counted.
    cross join lateral (
        values
        ('swing_rate', is_swing::integer::double),
        ('swing_value', if(is_swing, run_value, null)),
        ('take_value', if(not is_swing, run_value, null)),
        ('miss_rate', if(is_swing, is_miss::integer::double, null)),
        ('bat_speed', full_bat_speed),
        ('swing_length', full_swing_length)
    ) as m (measure, value)
    where fold >= 0
    group by all
),

others as (
    select
        f.scored_fold,
        s.* exclude (fold, total, n),
        sum(s.total) as total,
        sum(s.n) as n
    from folds as f
    inner join sums_by_fold as s on s.fold <> f.scored_fold
    group by all
),

filled as (
    select
        f.scored_fold,
        k.*,
        m.measure,
        coalesce(o.total, 0) as total,
        coalesce(o.n, 0) as n
    from folds as f
    cross join kinds as k
    cross join (select distinct measure from sums_by_fold) as m
    left join others as o using (
        scored_fold, grid_column, grid_row, balls_before, strikes_before, pitch_group, measure
    )
),

-- Each kind of pitch beside the larger groups it belongs to.
grouped as (
    select
        *,
        sum(total) over spot as spot_total,
        sum(n) over spot as spot_n,
        sum(total) over area as area_total,
        sum(n) over area as area_n,
        sum(total) over any_count / nullif(sum(n) over any_count, 0) as any_count_average
    from filled
    window
        spot as (
            partition by scored_fold, measure, grid_column, grid_row, balls_before, strikes_before
        ),
        area as (partition by scored_fold, measure, ring, balls_before, strikes_before),
        any_count as (partition by scored_fold, measure, ring)
),

-- Largest group first: the area in any count, the area in this count, this spot for all pitch
-- types, and then this exact kind of pitch.
shrunk as (
    select
        *,
        shrink(area_total, area_n, any_count_average) as area_average,
        shrink(spot_total, spot_n, area_average) as spot_average,
        shrink(total, n, spot_average) as average
    from grouped
)

select
    scored_fold,
    grid_column,
    grid_row,
    balls_before,
    strikes_before,
    pitch_group,
    max(average) filter (where measure = 'swing_rate') as swing_rate,
    max(average) filter (where measure = 'swing_value') as swing_value,
    max(average) filter (where measure = 'take_value') as take_value,
    max(average) filter (where measure = 'miss_rate') as miss_rate,
    max(average) filter (where measure = 'bat_speed') as bat_speed,
    max(average) filter (where measure = 'swing_length') as swing_length
from shrunk
group by all;

-- miss_costs: how many runs a miss costs, compared with a swing that touches the ball.
-- Grain: one row per fold being scored and count. Key: (scored_fold, balls_before, strikes_before).
create or replace table miss_costs as
select
    f.scored_fold,
    p.balls_before,
    p.strikes_before,
    avg(p.run_value) filter (where not p.is_miss)
        - avg(p.run_value) filter (where p.is_miss) as miss_cost
from (select distinct fold as scored_fold from pitches where is_scored) as f
inner join pitches as p on p.fold <> f.scored_fold and p.fold >= 0
where p.is_swing
group by all;

-- bat_speed_values: how many runs 1 mph of bat speed is worth on one swing.
-- Grain: one row per fold being scored. Key: scored_fold.
-- Misses are compared only with misses, and contact only with contact, in the same count. A miss
-- is already charged for in the contact part, so it must not be charged for again here.
create or replace table bat_speed_values as
with swings as (
    select
        a.scored_fold,
        p.balls_before,
        p.strikes_before,
        p.is_miss,
        p.run_value,
        p.full_bat_speed - a.bat_speed as extra_speed
    from pitches as p
    inner join pitch_averages as a
        on a.scored_fold <> p.fold
        and a.grid_column = p.grid_column
        and a.grid_row = p.grid_row
        and a.balls_before = p.balls_before
        and a.strikes_before = p.strikes_before
        and a.pitch_group = p.pitch_group
    where p.fold >= 0 and p.full_bat_speed is not null
),

compared as (
    select
        scored_fold,
        run_value - avg(run_value) over alike as run_value,
        extra_speed - avg(extra_speed) over alike as extra_speed
    from swings
    window alike as (partition by scored_fold, balls_before, strikes_before, is_miss)
)

select scored_fold, regr_slope(run_value, extra_speed) as runs_per_mph
from compared
group by scored_fold;
