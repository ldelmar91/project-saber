-- raw.savant_pitches: one pitch of one regular-season game, from Baseball Savant.
-- Grain: one row per pitch. Key: (game_pk, at_bat_number, pitch_number).
-- Holds the 46 columns we use, named as in the file. The cached files keep all 119, so adding
-- one later needs a reload, not a download. Savant documents them at
-- https://baseballsavant.mlb.com/csv-docs. Player IDs are MLB's.
-- des_says_bunt is ours: whether the play's description (des) mentions a bunt. Only a season in
-- progress uses it, so rows loaded before it was added can stay null.
-- launch_speed and launch_angle are filled in for fouls too. A blank is null, never 0.
create table if not exists raw.savant_pitches (
    season integer not null,
    -- Keys
    game_pk integer not null, at_bat_number integer not null, pitch_number integer not null,
    game_date date not null, batter integer not null, pitcher integer not null,
    -- Situation before the pitch. on_1b, on_2b and on_3b are the runners' IDs.
    inning integer not null, inning_topbot varchar not null, outs_when_up integer,
    balls integer, strikes integer, on_1b integer, on_2b integer, on_3b integer,
    stand varchar, p_throws varchar,
    -- The pitch
    pitch_type varchar, pitch_name varchar, release_speed double, release_spin_rate integer,
    release_extension double, pfx_x double, pfx_z double, plate_x double, plate_z double,
    zone integer, sz_top double, sz_bot double,
    -- The result
    type varchar not null, description varchar not null, events varchar,
    -- Contact, and what it was worth
    launch_speed double, launch_angle integer, launch_speed_angle integer, bb_type varchar,
    hit_distance_sc integer, hc_x double, hc_y double, estimated_ba_using_speedangle double,
    estimated_slg_using_speedangle double, estimated_woba_using_speedangle double,
    woba_value double, woba_denom integer,
    -- Swing, and change in expected runs
    bat_speed double, swing_length double, delta_run_exp double,
    _loaded_at timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (game_pk, at_bat_number, pitch_number)
);
alter table raw.savant_pitches add column if not exists des_says_bunt boolean;
