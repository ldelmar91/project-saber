-- raw.retrosheet_batting: one player's batting line in one game, from batting.csv.
-- Grain: one row per player per team per game per stattype. Key: (gid, id, team, stattype).
-- team is in the key because a traded player can appear for both teams in a suspended game.
-- Column names match the file. All stattype and gametype values are kept; staging filters them.
-- A blank is null, never 0.
create table if not exists raw.retrosheet_batting (
    season integer not null, gid varchar not null, id varchar not null, team varchar not null,
    b_lp integer, b_seq integer, stattype varchar not null, b_pa integer, b_ab integer,
    b_r integer, b_h integer, b_d integer, b_t integer, b_hr integer, b_rbi integer,
    b_sh integer, b_sf integer, b_hbp integer, b_w integer, b_iw integer, b_k integer,
    b_sb integer, b_cs integer, b_gdp integer, b_xi integer, b_roe integer, dh integer,
    ph integer, pr integer, date date not null, number integer, site varchar, vishome varchar,
    opp varchar, win integer, loss integer, tie integer, gametype varchar not null, box varchar,
    pbp varchar,
    _loaded_at timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (gid, id, team, stattype)
);
