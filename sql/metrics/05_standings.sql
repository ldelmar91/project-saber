-- metrics.standings: each team's record between two dates in one season, by division.
-- Grain: one row per team. Key: team_id.
-- Params: $start_date, $end_date (inclusive; for a full season, the season's first and last
-- game dates).
-- Source: Retrosheet's team game lines, for full seasons too (context/metrics.md, decision 1).
-- games_behind is 0 for a division leader, which displays as "-". Last 10 and streak count back
-- from the team's last game in the range, ordered by date and then game number, so the second
-- game of a doubleheader comes last.
with team_games as (
    select
        tg.season, tg.team_id, tg.wins, tg.losses,
        case when tg.wins > 0 then 'W' when tg.losses > 0 then 'L' else 'T' end as result,
        row_number() over (
            partition by tg.team_id order by tg.game_date desc, g.game_number desc
        ) as games_ago
    from analytics.fct_team_game as tg
    inner join analytics.fct_games as g on g.game_id = tg.game_id
    where tg.game_date between $start_date and $end_date
),

records as (
    select
        season, team_id,
        sum(wins) as wins, sum(losses) as losses,
        sum(wins) filter (where games_ago <= 10) as last_10_wins,
        sum(losses) filter (where games_ago <= 10) as last_10_losses,
        any_value(result) filter (where games_ago = 1) as last_result
    from team_games
    group by season, team_id
),

streaks as (
    select
        g.team_id,
        coalesce(min(g.games_ago) filter (where g.result <> r.last_result) - 1, count(*))
            as streak_length
    from team_games as g
    inner join records as r on r.team_id = g.team_id
    group by g.team_id
)

select
    r.team_id, t.team_name, t.league, t.division,
    r.wins, r.losses,
    round(r.wins / nullif(r.wins + r.losses, 0), 3) as winning_percentage,
    (max(r.wins - r.losses) over (partition by t.league, t.division) - (r.wins - r.losses)) / 2
        as games_behind,
    r.last_10_wins, r.last_10_losses,
    r.last_result || s.streak_length::varchar as streak,
    'retrosheet' as source
from records as r
inner join streaks as s on s.team_id = r.team_id
left join analytics.dim_teams as t on t.season = r.season and t.team_id = r.team_id
order by t.league, t.division, winning_percentage desc, r.wins desc, t.team_name
