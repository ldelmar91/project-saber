-- analytics.fct_advanced_pitching_season: one player's FanGraphs WAR as a pitcher for a season.
-- Grain: one row per player, with all teams combined. Key: (season, player_id).
-- fwar is FanGraphs' pitching WAR, which is based on FIP. Baseball-Reference's WAR is based on
-- runs allowed and can differ a lot. For a player's total, add fwar from
-- fct_advanced_batting_season.
-- Has no counts: for outs pitched, sum fct_pitching_season by player first, because it has a row
-- per stint. FIP is calculated from fct_plays when queried; FanGraphs' published value stays in
-- staging, as a check.
-- Source: FanGraphs.
create or replace table analytics.fct_advanced_pitching_season as
select
    f.season,
    p.player_id,
    f.fwar
from staging.fangraphs_pitching as f
left join analytics.dim_players as p on p.fangraphs_id = f.fangraphs_id;
