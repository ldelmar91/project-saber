-- analytics.fct_pitches: one pitch of one regular-season game, with its tracking data.
-- Grain: one row per pitch. Key: (game_id, at_bat_number, pitch_number).
-- The _before columns describe the situation before the pitch. bases_before is as in fct_plays.
--
-- Contact stats. Balls in play are pitch_result = 'in_play'. exit_velocity, launch_angle,
-- hit_distance_feet and is_hard_hit (1 at 95 mph or more, else 0) are filled in only for those,
-- because Savant also measures fouls. They are null for the few that weren't tracked. These
-- formulas match Savant's own leaderboards:
--   xwOBA                 = sum(expected_woba_value) / sum(expected_woba_denominator)
--   average exit velocity = avg(exit_velocity) filter (where not is_bunt)
--   hard-hit rate         = sum(is_hard_hit) / count(*) filter (where pitch_result = 'in_play')
-- expected_woba_value is an estimate for tracked balls in play, and the actual value of a walk,
-- strikeout or hit by pitch. Never average it.
--
-- plate_appearance_result and play_number are filled in on a plate appearance's last pitch.
-- Join to fct_plays on (game_id, play_number), never on at_bat_number, which is Savant's own
-- count. Leave out 'truncated_pa' (cut short, such as by a runner's out) when counting plate
-- appearances. When a player is replaced during one, Savant credits whoever finished it, but
-- official strikeouts and walks sometimes go to the player who left (18 times in 2025). For
-- home runs, hits and other results use the batting tables; here they are only a check.
--
-- plate_x_feet and horizontal_movement_feet are from the catcher's view. run_expectancy_change
-- is from the batting team's side: positive is good for the batter.
-- Source: Baseball Savant, with teams and is_bunt from Retrosheet. For a season Retrosheet hasn't
-- published, teams come from the MLB Stats API and is_bunt from Savant's description, which found
-- 1,230 of 2025's 1,268 bunts and no others. It misses bunts described only as an error or a
-- fielder's choice.
create or replace table analytics.fct_pitches as
select
    p.season,
    p.game_id,
    p.at_bat_number,
    p.pitch_number,
    g.game_date,
    p.inning,
    p.is_bottom,
    if(p.is_bottom, g.home_team_id, g.away_team_id) as batting_team_id,
    if(p.is_bottom, g.away_team_id, g.home_team_id) as fielding_team_id,
    b.player_id as batter_id,
    t.player_id as pitcher_id,
    p.batter_side,
    p.pitcher_hand,
    p.outs_before,
    p.balls_before,
    p.strikes_before,
    p.bases_before,
    p.pitch_type,
    p.pitch_name,
    p.pitch_speed,
    p.spin_rate,
    p.extension_feet,
    p.horizontal_movement_feet,
    p.vertical_movement_feet,
    p.plate_x_feet,
    p.plate_z_feet,
    p.strike_zone_area,
    p.strike_zone_top_feet,
    p.strike_zone_bottom_feet,
    p.pitch_result,
    p.pitch_description,
    p.plate_appearance_result,
    l.play_number,
    if(p.pitch_result = 'in_play', p.exit_velocity, null) as exit_velocity,
    if(p.pitch_result = 'in_play', p.launch_angle, null) as launch_angle,
    if(p.pitch_result = 'in_play', (p.exit_velocity >= 95)::integer, null) as is_hard_hit,
    p.contact_quality,
    p.batted_ball_type,
    case when p.pitch_result = 'in_play'
        then if(starts_with(p.game_id, 'mlb:'), p.des_says_bunt, r.is_bunt)
    end as is_bunt,
    if(p.pitch_result = 'in_play', p.hit_distance_feet, null) as hit_distance_feet,
    p.hit_coordinate_x,
    p.hit_coordinate_y,
    p.expected_batting_average,
    p.expected_slugging,
    p.expected_woba_value,
    p.woba_value,
    p.woba_denominator,
    -- Leaves out catcher's interference, which has no expected value.
    if(p.expected_woba_value is not null, p.woba_denominator, null) as expected_woba_denominator,
    p.bat_speed,
    p.swing_length_feet,
    p.run_expectancy_change
from staging.savant_pitches as p
-- Left joins, so an unmatched game or player shows up with nulls and fails the data tests
-- instead of disappearing.
left join analytics.fct_games as g on g.game_id = p.game_id
left join staging.plate_appearance_crosswalk as l
    on l.game_id = p.game_id
    and l.at_bat_number = p.at_bat_number
    and p.plate_appearance_result is not null
left join staging.retrosheet_plays as r
    on r.game_id = l.game_id and r.play_number = l.play_number
left join analytics.dim_players as b on b.mlb_id = p.batter_mlb_id
left join analytics.dim_players as t on t.mlb_id = p.pitcher_mlb_id;
