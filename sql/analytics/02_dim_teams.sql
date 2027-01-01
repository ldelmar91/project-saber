-- analytics.dim_teams: one team's name, league, division and code in each source, by season.
-- Grain: one row per team per season. Key: (season, team_id). Join on both columns, because
-- names, leagues and divisions change over time.
-- team_id is Retrosheet's code. In 2025 only the Angels differ from Lahman: ANA, not LAA.
-- Source: Lahman. A season it doesn't have yet comes from MLB's box scores, if they are loaded,
-- with the Lahman and Baseball Reference codes of the last season Lahman has for the team.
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
from staging.lahman_teams
union all by name
select
    m.season, m.team_id, m.team_name, m.league, m.division, m.franchise_id,
    c.lahman_team_id, c.bbref_team_id, m.ballpark
from staging.mlb_season_teams as m
left join (
    select
        team_id,
        max_by(lahman_team_id, season) as lahman_team_id,
        max_by(bbref_team_id, season) as bbref_team_id
    from staging.lahman_teams
    group by team_id
) as c on c.team_id = m.team_id
where m.season not in (select season from staging.lahman_teams);
