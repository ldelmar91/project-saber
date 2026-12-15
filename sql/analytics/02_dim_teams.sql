-- analytics.dim_teams: one team's name, league, division and code in each source, by season.
-- Grain: one row per team per season. Key: (season, team_id). Join on both columns, because
-- names, leagues and divisions change over time.
-- team_id is Retrosheet's code. In 2025 only the Angels differ from Lahman: ANA, not LAA.
-- Source: Lahman.
create or replace table analytics.dim_teams as
select
    season,
    team_id,
    team_name,
    league,
    division,
    franchise_id,
    lahman_team_id,
    bbref_team_id,
    ballpark
from staging.lahman_teams;
