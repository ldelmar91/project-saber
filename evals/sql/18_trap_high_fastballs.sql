-- Trap: who struggles against high fastballs? Grain: one row per batter in the worst 5 by either
-- reading. "High" is a four-seamer in the top third of the batter's strike zone or above it, and
-- "struggles" is a high whiff rate, with 100 swings or more (context/metrics.md, decision 18). A low
-- xwOBA is the other reading, shown because it names different batters. Its minimum is ours: 50
-- plate appearances ending on such a pitch.
with latest as (select max(season) as season from analytics.season_sources),

high_fastballs as (
    select
        p.batter_id,
        count(*) filter (where p.pitch_description in (
            'swinging_strike', 'swinging_strike_blocked', 'foul_tip', 'missed_bunt',
            'bunt_foul_tip', 'foul', 'foul_bunt', 'hit_into_play'
        )) as swings,
        count(*) filter (where p.pitch_description in (
            'swinging_strike', 'swinging_strike_blocked', 'foul_tip', 'missed_bunt',
            'bunt_foul_tip'
        )) as whiffs,
        sum(p.expected_woba_value) as expected_woba_value,
        sum(p.expected_woba_denominator) as plate_appearances
    from analytics.fct_pitches as p
    join latest on p.season = latest.season
    where p.pitch_type = 'FF'
        and p.plate_z_feet >= p.strike_zone_bottom_feet
            + (p.strike_zone_top_feet - p.strike_zone_bottom_feet) * 2 / 3
    group by p.batter_id
),

rates as (
    select
        batter_id,
        swings,
        plate_appearances,
        if(swings >= 100, round(100.0 * whiffs / swings, 1), null) as whiff_rate,
        if(
            plate_appearances >= 50, round(expected_woba_value / plate_appearances, 3), null
        ) as xwoba
    from high_fastballs
)

select
    n.player_name,
    r.whiff_rate,
    r.swings,
    r.xwoba,
    r.plate_appearances,
    if(r.whiff_rate is null, null, rank() over (order by r.whiff_rate desc nulls last))
        as whiff_rank,
    if(r.xwoba is null, null, rank() over (order by r.xwoba nulls last)) as xwoba_rank
from rates as r
join analytics.dim_players as n on n.player_id = r.batter_id
qualify whiff_rank <= 5 or xwoba_rank <= 5
order by whiff_rank nulls last, xwoba_rank
