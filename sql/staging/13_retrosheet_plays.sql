-- staging.retrosheet_plays: one play of one regular-season game.
-- Grain: one row per play. Key: (game_id, play_number).
-- Source: raw.retrosheet_plays. Keeps regular-season and tiebreaker games. Drops "NP" (no play)
-- rows, which mark events such as substitutions: no pitch result, out, run or runner movement.
-- play_number therefore has gaps.
-- game_date is the day the game started, from staging.retrosheet_games. The file dates each play
-- by the day it happened, which differs in a suspended game.
-- batter_side: for switch hitters the file says B, so this assumes they bat from the side
-- opposite the pitcher's throwing hand, which they nearly always do.
-- acting_runner_id: the runner who stole, was caught stealing or was picked off, taking the one
-- furthest along if there were several; on any other play, the runner furthest along. Null with
-- the bases empty.
-- batter_position and first_fielder are position numbers: 1 is pitcher to 9 is right field, 10 is
-- designated hitter and 11 is pinch-hitter.
-- first_result, second_result and third_result say what became of the runner who began the play
-- on that base: scored, out, or the base he reached. Null without a runner, and when the file
-- doesn't say, such as when another runner's out ended the inning.
create or replace table staging.retrosheet_plays as
select
    p.season,
    p.gid as game_id,
    pn as play_number,
    coalesce(g.game_date, p.date) as game_date,
    inning,
    top_bot = 1 as is_bottom,
    batteam as batting_team_id,
    pitteam as fielding_team_id,
    batter as batter_id,
    bat_f as batter_position,
    pitcher as pitcher_id,
    case
        when bathand <> 'B' then bathand
        when pithand = 'R' then 'L'
        when pithand = 'L' then 'R'
    end as batter_side,
    pithand as pitcher_hand,
    lp as lineup_position,
    case when top_bot = 1 then score_h else score_v end as batting_team_score_before,
    case when top_bot = 1 then score_v else score_h end as fielding_team_score_before,
    outs_pre as outs_before,
    outs_post as outs_after,
    br1_pre as runner_on_first_id,
    br2_pre as runner_on_second_id,
    br3_pre as runner_on_third_id,
    br1_post as runner_on_first_after_id,
    br2_post as runner_on_second_after_id,
    br3_post as runner_on_third_after_id,
    case
        when 1 in (sbh, csh, pko3) then br3_pre
        when 1 in (sb3, cs3, pko2) then br2_pre
        when 1 in (sb2, cs2, pko1) then br1_pre
        else coalesce(br3_pre, br2_pre, br1_pre)
    end as acting_runner_id,
    f2 as catcher_id,
    f3 as first_baseman_id,
    f4 as second_baseman_id,
    f5 as third_baseman_id,
    f6 as shortstop_id,
    f7 as left_fielder_id,
    f8 as center_fielder_id,
    f9 as right_fielder_id,
    firstf as first_fielder,
    case
        when br1_pre is null then null
        when brout1 > 0 then 'out'
        when run1 is not null then 'scored'
        when br3_post = br1_pre then 'third'
        when br2_post = br1_pre then 'second'
        when br1_post = br1_pre then 'first'
    end as first_result,
    case
        when br2_pre is null then null
        when brout2 > 0 then 'out'
        when run2 is not null then 'scored'
        when br3_post = br2_pre then 'third'
        when br2_post = br2_pre then 'second'
    end as second_result,
    case
        when br3_pre is null then null
        when brout3 > 0 then 'out'
        when run3 is not null then 'scored'
        when br3_post = br3_pre then 'third'
    end as third_result,
    balls,
    strikes,
    pitches as pitch_sequence,
    event as play_text,
    case hittype
        when 'G' then 'ground_ball' when 'BG' then 'ground_ball'
        when 'L' then 'line_drive' when 'BL' then 'line_drive'
        when 'F' then 'fly_ball'
        when 'P' then 'popup' when 'BP' then 'popup'
    end as batted_ball_type,
    bunt = 1 as is_bunt,
    runs,
    rbi as runs_batted_in,
    pa as plate_appearances,
    ab as at_bats,
    single + "double" + triple + hr as hits,
    single as singles,
    "double" as doubles,
    triple as triples,
    hr as home_runs,
    walk as walks,
    iw as intentional_walks,
    k as strikeouts,
    hbp as hit_by_pitch,
    sh as sacrifice_hits,
    sf as sacrifice_flies,
    gdp as grounded_into_double_plays,
    xi as reached_on_interference,
    roe as batter_reached_on_error
from raw.retrosheet_plays as p
left join staging.retrosheet_games as g on g.game_id = p.gid
where p.gametype in ('regular', 'playoff') and event <> 'NP';
