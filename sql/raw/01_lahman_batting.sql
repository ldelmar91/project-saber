-- raw.lahman_batting: one player's regular-season batting for one team, from Batting.csv.
-- Grain: one row per player per stint. Key: (season, playerID, stint).
-- Column names match the file, except that yearID is season. A blank is null, never 0.
create table if not exists raw.lahman_batting (
    season   integer not null,
    playerID varchar not null,
    stint    integer not null,
    teamID   varchar not null,
    lgID     varchar not null,
    G        integer,
    AB       integer,
    R        integer,
    H        integer,
    "2B"     integer,
    "3B"     integer,
    HR       integer,
    RBI      integer,
    SB       integer,
    CS       integer,
    BB       integer,
    SO       integer,
    IBB      integer,
    HBP      integer,
    SH       integer,
    SF       integer,
    GIDP     integer,
    _loaded_at timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (season, playerID, stint)
);
