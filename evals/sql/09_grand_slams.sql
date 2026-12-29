-- Which team hit the most grand slams? Grain: one row per team tied for the lead.
with latest as (select max(season) as season from analytics.season_sources)
select t.team_name, sum(p.home_runs) as grand_slams
from analytics.fct_plays as p
join latest on p.season = latest.season
join analytics.dim_teams as t on t.season = p.season and t.team_id = p.batting_team_id
where p.bases_before = '123'
group by t.team_name
qualify rank() over (order by sum(p.home_runs) desc) = 1
order by t.team_name
