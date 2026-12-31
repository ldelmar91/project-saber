-- pitches: every pitch the study may use, with what the hitter did and what kind of pitch it was.
-- Grain: one row per pitch. Key: (game_id, at_bat_number, pitch_number).
-- Parameters: $season, $scored_half (the half whose hitters get scores).
-- Reads the warehouse's fct_pitches and the study's own hitters table (split.csv).
--
-- fold says whose averages a pitch may help set:
--   1 to 5  a building hitter. His scores use averages from everyone outside his fold.
--   0       a hitter with too few pitches to be studied. He gets no score but helps set averages.
--   -1      a held-back hitter. He never helps set an average. His pitches are left out entirely
--           unless $scored_half is 'held_back', which happens once, at the end of the study.
create or replace table pitches as
with folds as (
    select
        player_id,
        half,
        if(
            half = 'building',
            -- Dealt out in a scrambled order, so nothing about a hitter decides his group.
            row_number() over (partition by half order by sha256(player_id || ':folds')) % 5 + 1,
            -1
        ) as fold
    from hitters
),

kept as (
    select
        p.*,
        coalesce(f.fold, 0) as fold,
        coalesce(f.half = $scored_half, false) as is_scored,
        -- Inside is negative for every hitter: plate_x_feet is the catcher's view, where a
        -- right-handed hitter stands on the negative side.
        if(p.batter_side = 'L', -p.plate_x_feet, p.plate_x_feet) as x_feet,
        -- A pitch is a strike if any of the ball touches the zone, so the zone is widened by the
        -- ball's radius (1.45 inches) on every side.
        1.45 / 12 as ball_radius
    from warehouse.analytics.fct_pitches as p
    left join folds as f on f.player_id = p.batter_id
    where p.season = $season
        and (f.half is null or f.half = 'building' or f.half = $scored_half)
        and p.pitch_description not in (
            'automatic_ball', 'automatic_strike', 'pitchout',
            'foul_bunt', 'missed_bunt', 'bunt_foul_tip'
        )
        and p.is_bunt is not true
        and p.plate_x_feet is not null
        and p.plate_z_feet is not null
        and p.strike_zone_top_feet is not null
        and p.strike_zone_bottom_feet is not null
),

placed as (
    select
        *,
        -- Thirds of the strike zone's width and height: 0 to 1, 1 to 2 and 2 to 3 are in the zone.
        (x_feet + 8.5 / 12 + ball_radius) / ((17.0 / 12 + 2 * ball_radius) / 3) as x_thirds,
        (plate_z_feet - strike_zone_bottom_feet + ball_radius)
            / ((strike_zone_top_feet - strike_zone_bottom_feet + 2 * ball_radius) / 3) as z_thirds
    from kept
)

select
    game_id,
    at_bat_number,
    pitch_number,
    game_date,
    batter_id,
    fold,
    is_scored,
    -- The 7 by 7 grid. 3 to 5 are the zone's thirds, 2 and 6 are just outside it, and 1 and 7 hold
    -- everything farther out. Column 1 is far inside; row 1 is far below.
    greatest(1, least(7, floor(x_thirds)::integer + 3)) as grid_column,
    greatest(1, least(7, floor(z_thirds)::integer + 3)) as grid_row,
    balls_before,
    strikes_before,
    case
        when pitch_type in ('FF', 'SI', 'FC') then 'fastball'
        when pitch_type in ('SL', 'ST', 'CU', 'KC', 'SV', 'CS') then 'breaking'
        when pitch_type in ('CH', 'FS', 'FO', 'SC') then 'offspeed'
        else 'other' -- eephus, knuckleball and unknown: 0.3% of pitches
    end as pitch_group,
    pitch_description in (
        'swinging_strike', 'swinging_strike_blocked', 'foul_tip', 'foul', 'hit_into_play'
    ) as is_swing,
    -- Saber's whiff rule (context/metrics.md, decision 17), without the bunts left out above.
    pitch_description in ('swinging_strike', 'swinging_strike_blocked', 'foul_tip') as is_miss,
    -- Below 50 mph is a checked or defensive swing, or a bad reading.
    if(is_swing and bat_speed >= 50, bat_speed, null) as full_bat_speed,
    if(is_swing and bat_speed >= 50, swing_length_feet, null) as full_swing_length,
    run_expectancy_change as run_value
from placed;
