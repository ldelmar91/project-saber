-- analytics.fct_advanced_batting_season: one player's FanGraphs batting metrics for a season.
-- Grain: one row per player, with all teams combined. Key: (season, player_id).
-- fwar is FanGraphs' WAR for batting, baserunning and fielding. Baseball-Reference's WAR is a
-- different calculation. For a player's total, add fwar from fct_advanced_pitching_season.
-- wrc_plus is adjusted for park and league: 100 is average, 120 is 20% better.
-- woba and wrc_plus are null for players who never batted. Never average woba, wrc_plus or any
-- other rate across players without weighting by plate appearances.
-- Has no counts: for plate appearances, sum fct_batting_season by player first, because it has
-- a row per stint.
-- Source: FanGraphs.
create or replace table analytics.fct_advanced_batting_season as
select
    f.season,
    p.player_id,
    f.fwar,
    f.woba,
    f.wrc_plus
from staging.fangraphs_batting as f
left join analytics.dim_players as p on p.fangraphs_id = f.fangraphs_id;
