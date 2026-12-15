-- staging.retrosheet_pitching: one pitcher's line in one regular-season game.
-- Grain: one row per pitcher per team per game. Key: (game_id, team_id, player_id).
-- Source: raw.retrosheet_pitching. Keeps stattype value, so no line is counted twice, and
-- regular-season and tiebreaker games. In the raw file p_w is walks and p_wp is wild pitches,
-- while wp, lp and save mark the pitchers of record.
-- A blank stat stays null (unknown). Only the 1-or-blank flags become 0, because there a blank
-- means "no" (design doc section 5).
create or replace table staging.retrosheet_pitching as
select
    season,
    gid as game_id,
    team as team_id,
    id as player_id,
    opp as opponent_team_id,
    date as game_date,
    vishome = 'h' as is_home,
    p_seq as pitching_order,  -- 1 for the starter
    coalesce(p_gs, 0) as games_started,
    coalesce(p_gf, 0) as games_finished,
    coalesce(p_cg, 0) as complete_games,
    coalesce(wp, 0) as wins,
    coalesce(lp, 0) as losses,
    coalesce(save, 0) as saves,
    p_ipouts as outs_pitched,
    p_bfp as batters_faced,
    p_h as hits_allowed,
    p_d as doubles_allowed,
    p_t as triples_allowed,
    p_r as runs_allowed,
    p_er as earned_runs,
    p_hr as home_runs_allowed,
    p_w as walks_allowed,
    p_iw as intentional_walks_allowed,
    p_k as pitcher_strikeouts,
    p_hbp as hit_batters,
    p_wp as wild_pitches,
    p_bk as balks,
    p_sh as sacrifice_hits_allowed,
    p_sf as sacrifice_flies_allowed,
    p_sb as stolen_bases_allowed,
    p_cs as runners_caught_stealing
from raw.retrosheet_pitching
where stattype = 'value' and gametype in ('regular', 'playoff');
