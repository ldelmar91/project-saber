-- Which team won the most games in doubleheaders? Grain: one row per team tied for the lead.
-- game_number is 0 for a single game, 1 or 2 in a doubleheader.
with latest as (select max(season) as season from analytics.season_sources)
select t.team_name, sum(g.wins) as wins, sum(g.losses) as losses
from analytics.fct_team_game as g
join latest on g.season = latest.season
join analytics.fct_games as s on s.game_id = g.game_id
join analytics.dim_teams as t on t.season = g.season and t.team_id = g.team_id
where s.game_number > 0
group by t.team_name
qualify rank() over (order by sum(g.wins) desc) = 1
order by t.team_name
