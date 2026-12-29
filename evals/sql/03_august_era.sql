-- Who had the best ERA in August? Grain: one row per qualified pitcher tied for the lead.
-- Qualified: 1 inning per game his team played in the month (context/metrics.md).
with latest as (select max(season) as season from analytics.season_sources),

august as (
    select g.*
    from analytics.fct_team_game as g
    join latest on g.season = latest.season
    where month(g.game_date) = 8
),

team_games as (
    select team_id, count(*) as team_games
    from august
    group by team_id
),

pitchers as (
    select
        p.player_id,
        sum(p.earned_runs) as earned_runs,
        sum(p.outs_pitched) as outs_pitched,
        max(t.team_games) as team_games
    from analytics.fct_pitching_game as p
    join august as a on a.game_id = p.game_id and a.team_id = p.team_id
    join team_games as t on t.team_id = p.team_id
    group by p.player_id
)

select
    n.player_name,
    round(27 * r.earned_runs / r.outs_pitched, 2) as earned_run_average,
    (r.outs_pitched // 3)::varchar || '.' || (r.outs_pitched % 3)::varchar as innings_pitched
from pitchers as r
join analytics.dim_players as n on n.player_id = r.player_id
where r.outs_pitched >= 3 * r.team_games
qualify rank() over (order by round(27 * r.earned_runs / r.outs_pitched, 2)) = 1
order by n.player_name
