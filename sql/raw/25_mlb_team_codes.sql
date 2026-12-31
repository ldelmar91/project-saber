-- raw.mlb_team_codes: the Retrosheet team code for each MLB team, and the season it starts.
-- Grain: one row per team and code change. Key: (mlb_team_id, first_season).
-- Source: reference/mlb_team_codes.csv, checked by hand. Lahman gives the same codes, but only
-- after the season. A team keeps its latest row until a newer one starts. mlb_abbreviation is
-- what box scores call the team: if it changes, saber.load stops until a person adds a row.
create table if not exists raw.mlb_team_codes (
    mlb_team_id      integer not null,
    first_season     integer not null,
    mlb_abbreviation varchar not null,
    team_id          varchar not null,
    primary key (mlb_team_id, first_season)
);
