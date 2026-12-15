-- staging.retrosheet_games: one regular-season game's date, teams, conditions and result.
-- Grain: one row per game. Key: game_id (Retrosheet's gid).
-- Source: raw.retrosheet_gameinfo. Keeps regular-season and tiebreaker games (gametype playoff).
-- Never filter on the raw tiebreaker column: it is the extra-inning rule, set for every game.
create or replace table staging.retrosheet_games as
select
    season,
    gid as game_id,
    date as game_date,
    number as game_number,  -- 0 for a single game, 1 or 2 in a doubleheader
    gametype as game_type,
    hometeam as home_team_id,
    visteam as away_team_id,
    hruns as home_runs_scored,
    vruns as away_runs_scored,
    wteam as winning_team_id,
    lteam as losing_team_id,
    wp as winning_pitcher_id,
    lp as losing_pitcher_id,
    save as save_pitcher_id,
    site as ballpark_id,
    daynight as day_or_night,
    starttime as start_time,
    timeofgame as duration_minutes,
    innings as scheduled_innings,
    attendance,
    usedh as used_designated_hitter,
    temp as temperature_f,
    suspend as completed_date,  -- only for suspended games, which count on game_date
    box = 'y' as has_box_score,
    pbp = 'y' as has_play_by_play
from raw.retrosheet_gameinfo
where gametype in ('regular', 'playoff');
