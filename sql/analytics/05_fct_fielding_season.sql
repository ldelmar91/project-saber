-- analytics.fct_fielding_season: one player's regular-season fielding totals at one position
-- for one team.
-- Grain: one row per player per stint per position. Key: (season, player_id, stint, position).
-- Don't add up games across positions: a player can play several positions in one game.
-- Left, center and right field are combined as OF. passed_balls, wild_pitches,
-- stolen_bases_allowed and runners_caught_stealing are filled in only for catchers.
-- Counts only. Source: Lahman.
create or replace table analytics.fct_fielding_season as
select
    b.season,
    p.player_id,
    b.stint,
    b.position,
    t.team_id,
    b.league,
    b.games,
    b.games_started,
    b.outs_played,
    b.putouts,
    b.assists,
    b.errors,
    b.double_plays,
    b.passed_balls,
    b.wild_pitches,
    b.stolen_bases_allowed,
    b.runners_caught_stealing
from staging.lahman_fielding as b
left join analytics.dim_players as p on p.lahman_player_id = b.lahman_player_id
left join analytics.dim_teams as t
    on t.season = b.season and t.lahman_team_id = b.lahman_team_id;
