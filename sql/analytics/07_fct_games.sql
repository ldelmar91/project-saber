-- analytics.fct_games: one regular-season game's date, teams, score and conditions.
-- Grain: one row per game. Key: game_id. Never identify a game by date and teams, because
-- doubleheaders share both; game_number is 0 for a single game, 1 or 2 in a doubleheader.
-- A suspended game counts on game_date, the day it started. completed_date is filled in only
-- for those games. Includes tiebreaker games (game_type playoff), never the postseason.
-- home_score and away_score are runs. save_pitcher_id is null when there was no save.
-- Source: Retrosheet.
-- A season Retrosheet hasn't published comes from the MLB Stats API instead, never both.
create or replace table analytics.fct_games as
select
    season,
    game_id,
    game_date,
    game_number,
    game_type,
    home_team_id,
    away_team_id,
    home_score,
    away_score,
    winning_team_id,
    losing_team_id,
    winning_pitcher_id,
    losing_pitcher_id,
    save_pitcher_id,
    ballpark_id,
    day_or_night,
    start_time,
    duration_minutes,
    scheduled_innings,
    attendance,
    used_designated_hitter,
    temperature_f,
    completed_date,
    has_box_score,
    has_play_by_play
from staging.retrosheet_games
union all by name
select * exclude (game_pk, expected_retrosheet_id)
from staging.mlb_games
where season not in (select season from staging.retrosheet_games);
