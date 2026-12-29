-- Of the top 10 home run hitters, who had the highest average exit velocity?
-- Grain: one row per hitter tied for the lead. Home runs from the season totals, exit velocity
-- from Savant without bunts. Everyone tied for tenth in home runs is included.
with latest as (select max(season) as season from analytics.season_sources),

sluggers as (
    select b.player_id, sum(b.home_runs) as home_runs
    from analytics.fct_batting_season_totals as b
    join latest on b.season = latest.season
    group by b.player_id
    qualify rank() over (order by sum(b.home_runs) desc) <= 10
),

contact as (
    select
        p.batter_id,
        round(avg(p.exit_velocity) filter (where not p.is_bunt), 1) as average_exit_velocity
    from analytics.fct_pitches as p
    join latest on p.season = latest.season
    where p.pitch_result = 'in_play'
    group by p.batter_id
)

select n.player_name, s.home_runs, c.average_exit_velocity
from sluggers as s
join contact as c on c.batter_id = s.player_id
join analytics.dim_players as n on n.player_id = s.player_id
qualify rank() over (order by c.average_exit_velocity desc) = 1
order by n.player_name
