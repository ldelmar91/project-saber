-- metrics.standings_by_date: each team's record at the end of every day, for the season chart.
-- Grain: one row per calendar date and team. Key: standings_date, team_id.
-- Params: $start_date, $end_date (inclusive, in one season; $start_date is the season's first
-- game date, so records count from opening day).
-- Source: Retrosheet's team game lines, as in 05_standings.sql, so the last date's W, L and
-- games_behind equal the division standings (context/metrics.md, decision 19).
-- A day off repeats the day before, a doubleheader counts once both games are in, and a
-- suspended game counts on game_date, the day it started. Every team that plays in the season
-- has a row from the first date, 0-0 until its first game.
-- games_above_500 is W - L. games_behind is measured from the division leader on that date.
with days as (
    select unnest(generate_series($start_date::date, $end_date::date, interval 1 day))::date
        as standings_date
),

teams as (
    select distinct season, team_id
    from analytics.fct_team_game
    where season = year($start_date::date)
),

team_days as (
    select team_id, game_date, sum(wins) as wins, sum(losses) as losses
    from analytics.fct_team_game
    where game_date between $start_date and $end_date
    group by team_id, game_date
),

records as (
    select
        d.standings_date, t.season, t.team_id,
        coalesce(sum(g.wins) over so_far, 0)::integer as wins,
        coalesce(sum(g.losses) over so_far, 0)::integer as losses
    from days as d
    cross join teams as t
    left join team_days as g on g.team_id = t.team_id and g.game_date = d.standings_date
    window so_far as (partition by t.team_id order by d.standings_date)
)

select
    r.standings_date, r.team_id, t.team_name, t.bbref_team_id as team_code,
    t.league, t.division,
    r.wins, r.losses,
    r.wins - r.losses as games_above_500,
    (
        max(r.wins - r.losses) over (partition by r.standings_date, t.league, t.division)
        - (r.wins - r.losses)
    ) / 2 as games_behind,
    'retrosheet' as source
from records as r
left join analytics.dim_teams as t on t.season = r.season and t.team_id = r.team_id
order by
    r.standings_date, t.league, t.division,
    coalesce(r.wins / nullif(r.wins + r.losses, 0), 0.5) desc, r.wins desc, t.team_name
