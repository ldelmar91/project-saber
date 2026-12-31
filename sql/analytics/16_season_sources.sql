-- analytics.season_sources: which source answers each season's totals (context/metrics.md,
-- decision 1). Decided once per season, never per stat or per table: every season-total metric
-- reads season_totals_source from here.
-- Grain: one row per season that Lahman, Retrosheet or the MLB Stats API has. Key: season.
-- lahman_complete is true when Lahman has every team in Retrosheet's season, each with at least
-- as many games as Retrosheet. A missing team or a partial release makes it false. A season
-- Retrosheet doesn't have is complete if Lahman has any team in it.
-- The team and game counts show why the flag is set.
-- games_source is where the season's games, standings and dates come from: retrosheet or mlb. It is
-- null when no games are loaded.
-- 'mlb' answers a season that neither has published: its game tables hold the MLB Stats API's
-- lines, and its numbers are provisional (docs/INGEST_DESIGN.md, rule 1).
create or replace table analytics.season_sources as
with lahman as (
    select season, team_id, games from analytics.fct_team_season
),

-- The game tables hold Retrosheet's season, or MLB's when Retrosheet has none.
mlb_seasons as (
    select distinct season
    from staging.mlb_games
    where season not in (select season from staging.retrosheet_games)
),

game_lines as (
    select
        season, team_id, count(*) as games,
        season in (select season from mlb_seasons) as is_mlb
    from analytics.fct_team_game
    group by season, team_id
),

teams as (
    select
        coalesce(l.season, g.season) as season,
        l.games as lahman_games,
        if(g.is_mlb, null, g.games) as retrosheet_games,
        g.games,
        coalesce(g.is_mlb, false) as is_mlb
    from lahman as l
    full join game_lines as g on g.season = l.season and g.team_id = l.team_id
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
                games is null or coalesce(lahman_games, 0) >= games
            ) as lahman_complete,
        bool_or(is_mlb) as is_mlb
    from teams
    group by season
)

select
    season,
    lahman_complete,
    case
        when lahman_complete then 'lahman'
        when is_mlb then 'mlb'
        else 'retrosheet'
    end as season_totals_source,
    case when is_mlb then 'mlb' when retrosheet_teams > 0 then 'retrosheet' end as games_source,
    lahman_teams,
    retrosheet_teams,
    lahman_team_games,
    retrosheet_team_games
from seasons
order by season
