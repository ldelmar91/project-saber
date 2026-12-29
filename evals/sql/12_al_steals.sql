-- Who led the NL in steals? Then: And the AL? Grain: one row per AL player tied for the lead.
-- The answer to the second question, which only makes sense after the first.
with latest as (select max(season) as season from analytics.season_sources)
select p.player_name, sum(b.stolen_bases) as stolen_bases
from analytics.fct_batting_season_totals as b
join latest on b.season = latest.season
join analytics.dim_players as p on p.player_id = b.player_id
where b.league = 'AL'
group by b.player_id, p.player_name
qualify rank() over (order by sum(b.stolen_bases) desc) = 1
order by p.player_name
