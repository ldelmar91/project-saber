-- raw.retrosheet_gameinfo: one game's date, teams, conditions and result, from gameinfo.csv.
-- Grain: one row per game. Key: gid.
-- Column names match the file. All gametype values are kept; staging filters them.
-- A blank is null, never 0.
create table if not exists raw.retrosheet_gameinfo (
    gid varchar not null, visteam varchar not null, hometeam varchar not null, site varchar,
    date date not null, number integer, starttime varchar, daynight varchar, innings integer,
    tiebreaker integer, usedh boolean, htbf varchar, timeofgame integer, attendance integer,
    fieldcond varchar, precip varchar, sky varchar, temp integer, winddir varchar,
    windspeed integer, oscorer varchar, forfeit varchar, suspend date, umphome varchar,
    ump1b varchar, ump2b varchar, ump3b varchar, umplf varchar, umprf varchar, wp varchar,
    lp varchar, save varchar, gametype varchar not null, vruns integer, hruns integer,
    wteam varchar, lteam varchar, line varchar, batteries varchar, lineups varchar, box varchar,
    pbp varchar, season integer not null,
    _loaded_at timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (gid)
);
