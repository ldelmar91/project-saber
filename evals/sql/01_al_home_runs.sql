-- Who led the AL in home runs? Grain: one row per player tied for the lead.
-- Counts only home runs hit for AL teams, as the AL title does.
with latest as (select max(season) as season from analytics.season_sources)
select p.player_name, sum(b.home_runs) as home_runs
from analytics.fct_batting_season_totals as b
join latest on b.season = latest.season
join analytics.dim_players as p on p.player_id = b.player_id
where b.league = 'AL'
group by b.player_id, p.player_name
qualify rank() over (order by sum(b.home_runs) desc) = 1
order by p.player_name
