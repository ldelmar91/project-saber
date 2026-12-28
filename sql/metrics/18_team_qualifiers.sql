-- metrics.team_qualifiers: each team's games between two dates, and the minimum a player of
-- that team needs to qualify for a rate stat over them.
-- Grain: one row per team that played between the dates. Key: team_id.
-- Params: $start_date, $end_date (inclusive; for a full season, the season's first and last
-- game dates).
-- Source: Retrosheet's team game lines, as the by-dates leaderboards count them.
-- Same rule as the leaderboards (context/metrics.md): 3.1 PA per team game, rounded, for
-- batters, and 1 inning (3 outs) per team game for pitchers.
with team_games as (
    select season, team_id, count(*) as team_games
    from analytics.fct_team_game
    where game_date between $start_date and $end_date
    group by season, team_id
)

select
    season, team_id, team_games,
    round(3.1 * team_games)::integer as qualifying_plate_appearances,
    3 * team_games as qualifying_outs
from team_games
order by team_id
