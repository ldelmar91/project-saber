-- How did the NL West finish? Grain: one row per team, best record first.
-- From Retrosheet's games, the source for standings.
with latest as (select max(season) as season from analytics.season_sources)
select
    t.team_name,
    sum(g.wins) as wins,
    sum(g.losses) as losses,
    round(sum(g.wins) / sum(g.wins + g.losses), 3) as winning_percentage
from analytics.fct_team_game as g
join latest on g.season = latest.season
join analytics.dim_teams as t on t.season = g.season and t.team_id = g.team_id
where t.league = 'NL' and t.division = 'West'
group by t.team_name
order by winning_percentage desc, t.team_name
