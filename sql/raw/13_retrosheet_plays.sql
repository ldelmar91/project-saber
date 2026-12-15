-- raw.retrosheet_plays: one play of one game, from plays.csv.
-- Grain: one row per play. Key: (gid, pn). pn numbers a game's plays in order, from 1.
-- Includes "NP" (no play) rows, which mark events such as substitutions. Staging drops them.
-- The _pre columns describe the situation before the play and _post after it. score_v and
-- score_h are before the play.
-- Column names match the file. All gametype values are kept; staging filters them.
-- A blank is null, never 0.
create table if not exists raw.retrosheet_plays (
    season integer not null, gid varchar not null, event varchar not null,
    inning integer not null, top_bot integer not null, vis_home integer, site varchar,
    batteam varchar not null, pitteam varchar not null, score_v integer, score_h integer,
    batter varchar not null, pitcher varchar not null, lp integer, bat_f integer,
    bathand varchar, pithand varchar, balls integer, strikes integer, "count" varchar,
    pitches varchar, nump integer, pa integer, ab integer, single integer, "double" integer,
    triple integer, hr integer, sh integer, sf integer, hbp integer, walk integer, k integer,
    xi integer, roe integer, fc integer, othout integer, noout integer, oth integer,
    bip integer, bunt integer, ground integer, fly integer, line integer, iw integer,
    gdp integer, othdp integer, tp integer, fle integer, wp integer, pb integer, bk integer,
    oa integer, di integer, sb2 integer, sb3 integer, sbh integer, cs2 integer, cs3 integer,
    csh integer, pko1 integer, pko2 integer, pko3 integer, k_safe integer, e1 integer,
    e2 integer, e3 integer, e4 integer, e5 integer, e6 integer, e7 integer, e8 integer,
    e9 integer, outs_pre integer, outs_post integer, br1_pre varchar, br2_pre varchar,
    br3_pre varchar, br1_post varchar, br2_post varchar, br3_post varchar, lob_id1 varchar,
    lob_id2 varchar, lob_id3 varchar, pr1_pre varchar, pr2_pre varchar, pr3_pre varchar,
    pr1_post varchar, pr2_post varchar, pr3_post varchar, run_b varchar, run1 varchar,
    run2 varchar, run3 varchar, prun_b varchar, prun1 varchar, prun2 varchar, prun3 varchar,
    ur_b integer, ur1 integer, ur2 integer, ur3 integer, rbi_b integer, rbi1 integer,
    rbi2 integer, rbi3 integer, runs integer, rbi integer, er integer, tur integer,
    sb2_id varchar, sb3_id varchar, sbh_id varchar, cs2_id varchar, cs3_id varchar,
    csh_id varchar, l1 varchar, l2 varchar, l3 varchar, l4 varchar, l5 varchar, l6 varchar,
    l7 varchar, l8 varchar, l9 varchar, lf1 integer, lf2 integer, lf3 integer, lf4 integer,
    lf5 integer, lf6 integer, lf7 integer, lf8 integer, lf9 integer, f2 varchar, f3 varchar,
    f4 varchar, f5 varchar, f6 varchar, f7 varchar, f8 varchar, f9 varchar, po0 integer,
    po1 integer, po2 integer, po3 integer, po4 integer, po5 integer, po6 integer, po7 integer,
    po8 integer, po9 integer, a1 integer, a2 integer, a3 integer, a4 integer, a5 integer,
    a6 integer, a7 integer, a8 integer, a9 integer, fseq varchar, batout1 integer,
    batout2 integer, batout3 integer, brout_b integer, brout1 integer, brout2 integer,
    brout3 integer, firstf integer, loc varchar, hittype varchar, dpopp integer, "pivot" integer,
    pn integer not null, umphome varchar, ump1b varchar, ump2b varchar, ump3b varchar,
    umplf varchar, umprf varchar, date date not null, gametype varchar not null, pbp varchar,
    _loaded_at timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (gid, pn)
);
