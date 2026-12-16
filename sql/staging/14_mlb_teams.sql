-- staging.mlb_teams: the Retrosheet team code for MLB's numeric team ID, by season.
-- Grain: one row per team per season. Key: (season, mlb_team_id).
-- Source: raw.mlb_teams, joined to each season's Lahman teams.
create or replace table staging.mlb_teams as
select
    t.season,
    m.mlb_team_id,
    t.team_id
from raw.mlb_teams as m
inner join staging.lahman_teams as t on t.franchise_id = m.franchise_id;
