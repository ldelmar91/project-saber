-- staging.retrosheet_batting: one player's batting line in one regular-season game.
-- Grain: one row per player per team per game. Key: (game_id, team_id, player_id). The team is
-- in the key because a traded player can appear for both teams in a suspended game.
-- Source: raw.retrosheet_batting. Keeps stattype value, so no line is counted twice, and
-- regular-season and tiebreaker games. Lines with no plate appearance stay: games played, and
-- some runs and steals, depend on them.
-- A blank stat stays null (unknown). Only the 1-or-blank flags become 0, because there a blank
-- means "no" (design doc section 5).
create or replace table staging.retrosheet_batting as
select
    season,
    gid as game_id,
    team as team_id,
    id as player_id,
    opp as opponent_team_id,
    date as game_date,
    vishome = 'h' as is_home,
    b_lp as lineup_position,
    coalesce(dh, 0) as played_designated_hitter,
    coalesce(ph, 0) as pinch_hit,
    coalesce(pr, 0) as pinch_ran,
    b_pa as plate_appearances,
    b_ab as at_bats,
    b_r as runs,
    b_h as hits,
    b_d as doubles,
    b_t as triples,
    b_hr as home_runs,
    b_rbi as runs_batted_in,
    b_sb as stolen_bases,
    b_cs as caught_stealing,
    b_w as walks,
    b_iw as intentional_walks,
    b_k as strikeouts,
    b_hbp as hit_by_pitch,
    b_sh as sacrifice_hits,
    b_sf as sacrifice_flies,
    b_gdp as grounded_into_double_plays,
    b_xi as reached_on_interference,
    b_roe as reached_with_no_out_made
from raw.retrosheet_batting
where stattype = 'value' and gametype in ('regular', 'playoff');
