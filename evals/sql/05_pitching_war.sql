-- Which pitcher had the most WAR? Grain: one row per pitcher tied for the lead.
-- WAR is shown to one place, so pitchers equal at one place are tied (context/metrics.md).
with latest as (select max(season) as season from analytics.season_sources)
select p.player_name, round(sum(w.pitcher_war), 1) as pitcher_war
from analytics.fct_pitcher_war_game as w
join latest on w.season = latest.season
join analytics.dim_players as p on p.player_id = w.player_id
group by w.player_id, p.player_name
qualify rank() over (order by round(sum(w.pitcher_war), 1) desc) = 1
order by p.player_name
