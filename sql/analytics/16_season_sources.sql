-- analytics.season_sources: which source answers each season's totals (context/metrics.md,
-- decision 1). Decided once per season, never per stat or per table: every season-total metric
-- reads season_totals_source from here.
-- Grain: one row per season that Lahman or Retrosheet has. Key: season.
-- lahman_complete is true when Lahman has every team in Retrosheet's season, each with at least
-- as many games as Retrosheet. A missing team or a partial release makes it false. A season
-- Retrosheet doesn't have is complete if Lahman has any team in it.
-- The team and game counts show why the flag is set.
create or replace table analytics.season_sources as
with lahman as (
    select season, team_id, games from analytics.fct_team_season
),

retrosheet as (
    select season, team_id, count(*) as games
    from analytics.fct_team_game
    group by season, team_id
),

teams as (
    select
        coalesce(l.season, r.season) as season,
        l.games as lahman_games,
        r.games as retrosheet_games
    from lahman as l
    full join retrosheet as r on r.season = l.season and r.team_id = l.team_id
),

seasons as (
    select
        season,
        count(lahman_games) as lahman_teams,
        count(retrosheet_games) as retrosheet_teams,
        coalesce(sum(lahman_games), 0) as lahman_team_games,
        coalesce(sum(retrosheet_games), 0) as retrosheet_team_games,
        count(lahman_games) > 0
            and bool_and(
                retrosheet_games is null or coalesce(lahman_games, 0) >= retrosheet_games
            ) as lahman_complete
    from teams
    group by season
)

select
    season,
    lahman_complete,
    if(lahman_complete, 'lahman', 'retrosheet') as season_totals_source,
    lahman_teams,
    retrosheet_teams,
    lahman_team_games,
    retrosheet_team_games
from seasons
order by season
