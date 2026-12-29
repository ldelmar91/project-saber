-- staging.fangraphs_park_factors: one team's five-year park factor for a season.
-- Grain: one row per season and team. Key: (season, team_nickname).
-- Source: raw.fangraphs_park_factors. FanGraphs gives only a nickname, such as Red Sox.
-- park_factor is a ratio: FanGraphs' 112 becomes 1.12.
create or replace table staging.fangraphs_park_factors as
select
    season,
    Team as team_nickname,
    "Basic (5yr)" / 100 as park_factor
from raw.fangraphs_park_factors;
