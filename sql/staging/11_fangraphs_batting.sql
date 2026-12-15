-- staging.fangraphs_batting: one player's FanGraphs batting metrics for a season.
-- Grain: one row per player, with all teams combined. Key: (season, fangraphs_id).
-- Source: raw.fangraphs_batting. The counts are only for checking against Lahman.
-- FanGraphs reports a wOBA of 0 for players who never batted. It is null here, because they have
-- no wOBA; 0 would rank them as the worst hitters.
create or replace table staging.fangraphs_batting as
select
    season,
    playerid as fangraphs_id,
    xMLBAMID as mlb_id,
    PlayerName as player_name,
    G as games,
    PA as plate_appearances,
    HR as home_runs,
    BB as walks,
    SO as strikeouts,
    WAR as fwar,
    case when PA > 0 then wOBA end as woba,
    case when PA > 0 then "wRC+" end as wrc_plus
from raw.fangraphs_batting;
