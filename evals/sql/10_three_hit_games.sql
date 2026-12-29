-- Who had the most games with three or more hits? Grain: one row per player tied for the lead.
with latest as (select max(season) as season from analytics.season_sources)
select p.player_name, count(distinct b.game_id) as games
from analytics.fct_batting_game as b
join latest on b.season = latest.season
join analytics.dim_players as p on p.player_id = b.player_id
where b.hits >= 3
group by b.player_id, p.player_name
qualify rank() over (order by count(distinct b.game_id) desc) = 1
order by p.player_name
