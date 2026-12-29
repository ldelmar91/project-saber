-- Trap: whose spin rate dropped most in the last 30 days of the season?
-- Grain: one row per pitcher in the top 5 by either measure. Compares the season's last 30 days
-- with everything before. overall_change is the trap: it moves when the pitch mix does.
-- same_pitch_change compares each pitch type with itself, weighted by how often he threw it in
-- the last 30 days. Minimums (context/metrics.md, decision 18): 25 of a pitch type in each period,
-- and 100 pitches of those types in each.
with latest as (select max(season) as season from analytics.season_sources),

pitches as (
    select
        p.pitcher_id,
        p.pitch_type,
        p.spin_rate,
        p.game_date > max(p.game_date) over () - 30 as is_late
    from analytics.fct_pitches as p
    join latest on p.season = latest.season
),

overall as (
    select
        pitcher_id,
        avg(spin_rate) filter (where is_late)
            - avg(spin_rate) filter (where not is_late) as overall_change,
        count(spin_rate) filter (where is_late) as late_pitches,
        count(spin_rate) filter (where not is_late) as earlier_pitches
    from pitches
    group by pitcher_id
    having late_pitches >= 100 and earlier_pitches >= 100
),

by_type as (
    select
        pitcher_id,
        pitch_type,
        avg(spin_rate) filter (where is_late)
            - avg(spin_rate) filter (where not is_late) as change,
        count(spin_rate) filter (where is_late) as late_pitches,
        count(spin_rate) filter (where not is_late) as earlier_pitches
    from pitches
    where pitch_type is not null
    group by pitcher_id, pitch_type
    having late_pitches >= 25 and earlier_pitches >= 25
),

same_pitch as (
    select pitcher_id, sum(change * late_pitches) / sum(late_pitches) as same_pitch_change
    from by_type
    group by pitcher_id
    having sum(late_pitches) >= 100 and sum(earlier_pitches) >= 100
)

select
    n.player_name,
    round(o.overall_change) as overall_change,
    round(s.same_pitch_change) as same_pitch_change,
    o.late_pitches,
    o.earlier_pitches,
    rank() over (order by o.overall_change) as overall_rank,
    rank() over (order by s.same_pitch_change) as same_pitch_rank
from overall as o
join same_pitch as s on s.pitcher_id = o.pitcher_id
join analytics.dim_players as n on n.player_id = o.pitcher_id
qualify overall_rank <= 5 or same_pitch_rank <= 5
order by same_pitch_rank
