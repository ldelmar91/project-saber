-- raw.retrosheet_teamstats: one team's line in one game, from teamstats.csv.
-- Grain: one row per team per game per stattype. Key: (gid, team, stattype).
-- Column names match the file. All stattype and gametype values are kept; staging filters them.
-- A blank is null, never 0.
create table if not exists raw.retrosheet_teamstats (
    season integer not null, gid varchar not null, team varchar not null, inn1 integer,
    inn2 integer, inn3 integer, inn4 integer, inn5 integer, inn6 integer, inn7 integer,
    inn8 integer, inn9 integer, inn10 integer, inn11 integer, inn12 integer, inn13 integer,
    inn14 integer, inn15 integer, inn16 integer, inn17 integer, inn18 integer, inn19 integer,
    inn20 integer, inn21 integer, inn22 integer, inn23 integer, inn24 integer, inn25 integer,
    inn26 integer, inn27 integer, inn28 integer, lob integer, mgr varchar,
    stattype varchar not null, b_pa integer, b_ab integer, b_r integer, b_h integer,
    b_d integer, b_t integer, b_hr integer, b_rbi integer, b_sh integer, b_sf integer,
    b_hbp integer, b_w integer, b_iw integer, b_k integer, b_sb integer, b_cs integer,
    b_gdp integer, b_xi integer, b_roe integer, p_ipouts integer, p_noout integer,
    p_bfp integer, p_h integer, p_d integer, p_t integer, p_hr integer, p_r integer,
    p_er integer, p_w integer, p_iw integer, p_k integer, p_hbp integer, p_wp integer,
    p_bk integer, p_sh integer, p_sf integer, p_sb integer, p_cs integer, p_pb integer,
    d_po integer, d_a integer, d_e integer, d_dp integer, d_tp integer, d_pb integer,
    d_wp integer, d_sb integer, d_cs integer, start_l1 varchar, start_l2 varchar,
    start_l3 varchar, start_l4 varchar, start_l5 varchar, start_l6 varchar, start_l7 varchar,
    start_l8 varchar, start_l9 varchar, start_f1 varchar, start_f2 varchar, start_f3 varchar,
    start_f4 varchar, start_f5 varchar, start_f6 varchar, start_f7 varchar, start_f8 varchar,
    start_f9 varchar, start_f10 varchar, date date not null, number integer, site varchar,
    vishome varchar, opp varchar, win integer, loss integer, tie integer,
    gametype varchar not null, box varchar, pbp varchar,
    _loaded_at timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (gid, team, stattype)
);
