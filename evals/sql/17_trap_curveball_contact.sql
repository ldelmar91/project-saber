-- Trap: who hits the ball hardest against curveballs? Grain: one row per batter, top 5 or tied.
-- Curveballs, knuckle curves and slow curves; bunts left out. Minimum: 25 tracked balls in play
-- (context/metrics.md, decision 18). With no minimum, a batter with one hard-hit ball leads.
with latest as (select max(season) as season from analytics.season_sources)
select
    n.player_name,
    round(avg(p.exit_velocity), 1) as average_exit_velocity,
    count(p.exit_velocity) as balls_in_play
from analytics.fct_pitches as p
join latest on p.season = latest.season
join analytics.dim_players as n on n.player_id = p.batter_id
where p.pitch_type in ('CU', 'KC', 'CS')
    and p.pitch_result = 'in_play'
    and not p.is_bunt
group by p.batter_id, n.player_name
having count(p.exit_velocity) >= 25
qualify rank() over (order by round(avg(p.exit_velocity), 1) desc) <= 5
order by average_exit_velocity desc, n.player_name
