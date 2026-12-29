-- raw.fangraphs_park_factors: one team's park factor for a season, from FanGraphs' Guts page.
-- Grain: one row per season and team. Key: (season, Team). Team is a nickname, such as Red Sox.
-- Holds the five-year factor, which wRC+ uses, and the FIP factor, which pitcher WAR uses. The
-- cached file keeps the others.
-- Column names match the file, except that Season is season.
create table if not exists raw.fangraphs_park_factors (
    season        integer not null,
    Team          varchar not null,
    "Basic (5yr)" double,  -- 100 is neutral
    _loaded_at    timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (season, Team)
);
-- Added for WAR. A database made before then gets it here, empty until FanGraphs is loaded again.
alter table raw.fangraphs_park_factors add column if not exists FIP double;  -- 100 is neutral
