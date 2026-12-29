-- How many home runs did Max Muncy hit? Grain: one row per player with that name.
-- The one query that filters on a name: finding everyone who shares it is the point.
with latest as (select max(season) as season from analytics.season_sources)
select
    p.player_name,
    string_agg(t.team_name, ', ' order by b.team_order) as teams,
    sum(b.home_runs) as home_runs
from analytics.dim_players as p
join analytics.fct_batting_season_totals as b on b.player_id = p.player_id
join latest on b.season = latest.season
join analytics.dim_teams as t on t.season = b.season and t.team_id = b.team_id
where p.player_name = 'Max Muncy'
group by p.player_id, p.player_name
order by home_runs desc
