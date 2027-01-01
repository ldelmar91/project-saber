-- staging.savant_pitches: one pitch of one regular-season game, with readable names.
-- Grain: one row per pitch. Key: (game_pk, at_bat_number, pitch_number).
-- Source: raw.savant_pitches, plus game_id from staging.game_crosswalk. game_id is null for a
-- game that isn't in the crosswalk. The fetch asks for regular-season games only.
-- Keeps exit velocity and launch angle for fouls; analytics.fct_pitches doesn't.
create or replace table staging.savant_pitches as
select
    p.season,
    x.game_id,
    p.game_pk,
    p.at_bat_number,
    p.pitch_number,
    p.game_date,
    p.batter as batter_mlb_id,
    p.pitcher as pitcher_mlb_id,
    p.inning,
    p.inning_topbot = 'Bot' as is_bottom,
    p.outs_when_up as outs_before,
    p.balls as balls_before,
    p.strikes as strikes_before,
    concat(
        if(p.on_1b is null, '_', '1'),
        if(p.on_2b is null, '_', '2'),
        if(p.on_3b is null, '_', '3')
    ) as bases_before,
    p.stand as batter_side,
    p.p_throws as pitcher_hand,
    p.pitch_type,
    p.pitch_name,
    p.release_speed as pitch_speed,
    p.release_spin_rate as spin_rate,
    p.release_extension as extension_feet,
    p.pfx_x as horizontal_movement_feet,
    p.pfx_z as vertical_movement_feet,
    p.plate_x as plate_x_feet,
    p.plate_z as plate_z_feet,
    p.zone as strike_zone_area,
    p.sz_top as strike_zone_top_feet,
    p.sz_bot as strike_zone_bottom_feet,
    case p.type when 'B' then 'ball' when 'S' then 'strike' when 'X' then 'in_play' end
        as pitch_result,
    p.description as pitch_description,
    p.events as plate_appearance_result,
    p.launch_speed as exit_velocity,
    p.launch_angle,
    case p.launch_speed_angle
        when 1 then 'weak'
        when 2 then 'topped'
        when 3 then 'under'
        when 4 then 'flare_or_burner'
        when 5 then 'solid_contact'
        when 6 then 'barrel'
    end as contact_quality,
    p.bb_type as batted_ball_type,
    p.des_says_bunt,
    p.hit_distance_sc as hit_distance_feet,
    p.hc_x as hit_coordinate_x,
    p.hc_y as hit_coordinate_y,
    p.estimated_ba_using_speedangle as expected_batting_average,
    p.estimated_slg_using_speedangle as expected_slugging,
    p.estimated_woba_using_speedangle as expected_woba_value,
    p.woba_value,
    p.woba_denom as woba_denominator,
    p.bat_speed,
    p.swing_length as swing_length_feet,
    p.delta_run_exp as run_expectancy_change
from raw.savant_pitches as p
left join staging.game_crosswalk as x on x.game_pk = p.game_pk;
