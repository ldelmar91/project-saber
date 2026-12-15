-- raw.retrosheet_pitching: one pitcher's line in one game, from pitching.csv.
-- Grain: one row per pitcher per team per game per stattype. Key: (gid, id, team, stattype).
-- p_w is walks and p_wp is wild pitches; wp, lp and save are 1 for the pitcher of record.
-- Column names match the file. All stattype and gametype values are kept; staging filters them.
-- A blank is null, never 0.
create table if not exists raw.retrosheet_pitching (
    season integer not null, gid varchar not null, id varchar not null, team varchar not null,
    p_seq integer, stattype varchar not null, p_ipouts integer, p_noout integer, p_bfp integer,
    p_h integer, p_d integer, p_t integer, p_hr integer, p_r integer, p_er integer, p_w integer,
    p_iw integer, p_k integer, p_hbp integer, p_wp integer, p_bk integer, p_sh integer,
    p_sf integer, p_sb integer, p_cs integer, p_pb integer, wp integer, lp integer,
    save integer, p_gs integer, p_gf integer, p_cg integer, date date not null, number integer,
    site varchar, vishome varchar, opp varchar, win integer, loss integer, tie integer,
    gametype varchar not null, box varchar, pbp varchar,
    _loaded_at timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (gid, id, team, stattype)
);
