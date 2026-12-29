-- analytics.fct_advanced_batting_season: one player's FanGraphs WAR as a batter for a season.
-- Grain: one row per player, with all teams combined. Key: (season, player_id).
-- fwar is FanGraphs' WAR for batting, baserunning and fielding. Baseball-Reference's WAR is a
-- different calculation. For a player's total, add fwar from fct_advanced_pitching_season.
-- Has no counts: for plate appearances, sum fct_batting_season by player first, because it has
-- a row per stint. wOBA, wRC+ and the other advanced stats are calculated from fct_plays when
-- queried; FanGraphs' published values stay in staging, as a check.
-- Source: FanGraphs.
create or replace table analytics.fct_advanced_batting_season as
select
    f.season,
    p.player_id,
    f.fwar
from staging.fangraphs_batting as f
left join analytics.dim_players as p on p.fangraphs_id = f.fangraphs_id;
