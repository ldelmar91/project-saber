-- raw.mlb_teams: MLB's numeric team ID for each of Lahman's franchises.
-- Grain: one row per franchise. Key: franchise_id.
-- Source: reference/mlb_teams.csv, made by hand. A franchise keeps both IDs when it moves or
-- changes its name, so the file has no seasons.
create table if not exists raw.mlb_teams (
    franchise_id varchar primary key,
    mlb_team_id  integer not null unique
);
