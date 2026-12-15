-- staging.fangraphs_pitching: one player's FanGraphs pitching metrics for a season.
-- Grain: one row per player, with all teams combined. Key: (season, fangraphs_id).
-- Source: raw.fangraphs_pitching. The counts are only for checking against Lahman.
-- Turns innings such as 6.2 (6 innings and 2 outs) into outs.
create or replace table staging.fangraphs_pitching as
select
    season,
    playerid as fangraphs_id,
    xMLBAMID as mlb_id,
    PlayerName as player_name,
    G as games,
    (floor(IP) * 3 + (IP - floor(IP)) * 10)::integer as outs_pitched,
    HR as home_runs_allowed,
    BB as walks_allowed,
    SO as pitcher_strikeouts,
    WAR as fwar,
    FIP as fip
from raw.fangraphs_pitching;
