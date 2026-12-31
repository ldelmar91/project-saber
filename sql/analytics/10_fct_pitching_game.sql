-- analytics.fct_pitching_game: one pitcher's line in one regular-season game.
-- Grain: one row per pitcher per team per game. Key: (game_id, team_id, player_id).
-- games_started, games_finished, complete_games, wins, losses and saves are 1 or 0.
-- Counts only: ERA is 27 * sum(earned_runs) / sum(outs_pitched). Innings are outs_pitched / 3.
-- Source: Retrosheet.
-- A season Retrosheet hasn't published comes from the MLB Stats API instead, never both.
create or replace table analytics.fct_pitching_game as
select
    season,
    game_id,
    team_id,
    player_id,
    opponent_team_id,
    game_date,
    is_home,
    pitching_order,
    games_started,
    games_finished,
    complete_games,
    wins,
    losses,
    saves,
    outs_pitched,
    batters_faced,
    hits_allowed,
    doubles_allowed,
    triples_allowed,
    runs_allowed,
    earned_runs,
    home_runs_allowed,
    walks_allowed,
    intentional_walks_allowed,
    pitcher_strikeouts,
    hit_batters,
    wild_pitches,
    balks,
    sacrifice_hits_allowed,
    sacrifice_flies_allowed,
    stolen_bases_allowed,
    runners_caught_stealing
from staging.retrosheet_pitching
union all by name
select *
from staging.mlb_pitching
where season not in (select season from staging.retrosheet_games);
