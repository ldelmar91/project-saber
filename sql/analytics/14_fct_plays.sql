-- analytics.fct_plays: one play of one regular-season game, with the situation before it.
-- Grain: one row per play. Key: (game_id, play_number). Order by play_number, which has gaps.
-- Most plays are plate appearances. Others, such as steals and wild pitches, have
-- plate_appearances = 0 and happen while batter_id is at bat, so count plate appearances with
-- sum(plate_appearances), never count(*).
-- The counting columns are 0 or 1 (runs and runs_batted_in go to 4) and describe what batter_id
-- did, so sums give AVG, OBP and SLG for any split: by batter_id, or against pitcher_id.
-- Two exceptions: runs are everyone who scored on the play, not runs scored by batter_id; and
-- they are not the runs charged to pitcher_id, who may have inherited the runners. For those, use
-- fct_batting_game and fct_pitching_game.
-- bases_before and bases_after show occupied bases: '___' is empty, '1_3' is first and third.
-- bases_after is '___' once the half-inning is over.
-- Extra innings start with a runner on second, so leave them out of run expectancy. Leave out
-- the ninth too, because a winning run ends the game early.
-- batter_side is assumed for switch hitters: opposite the pitcher's hand.
-- Source: Retrosheet.
create or replace table analytics.fct_plays as
select
    season,
    game_id,
    play_number,
    game_date,
    inning,
    is_bottom,
    batting_team_id,
    fielding_team_id,
    batter_id,
    pitcher_id,
    batter_side,
    pitcher_hand,
    lineup_position,
    batting_team_score_before,
    fielding_team_score_before,
    outs_before,
    outs_after,
    concat(
        if(runner_on_first_id is null, '_', '1'),
        if(runner_on_second_id is null, '_', '2'),
        if(runner_on_third_id is null, '_', '3')
    ) as bases_before,
    concat(
        if(runner_on_first_after_id is null, '_', '1'),
        if(runner_on_second_after_id is null, '_', '2'),
        if(runner_on_third_after_id is null, '_', '3')
    ) as bases_after,
    runner_on_second_id is not null or runner_on_third_id is not null
        as has_runner_in_scoring_position,
    runner_on_first_id,
    runner_on_second_id,
    runner_on_third_id,
    balls,
    strikes,
    pitch_sequence,
    play_text,
    batted_ball_type,
    is_bunt,
    runs,
    runs_batted_in,
    plate_appearances,
    at_bats,
    hits,
    singles,
    doubles,
    triples,
    home_runs,
    walks,
    intentional_walks,
    strikeouts,
    hit_by_pitch,
    sacrifice_hits,
    sacrifice_flies,
    grounded_into_double_plays,
    reached_on_interference,
    batter_reached_on_error
from staging.retrosheet_plays;
