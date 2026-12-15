-- raw.lahman_pitching: one player's regular-season pitching for one team, from Pitching.csv.
-- Grain: one row per player per stint. Key: (season, playerID, stint).
-- Innings are stored as outs (IPouts).
-- Column names match the file, except that yearID is season. A blank is null, never 0.
create table if not exists raw.lahman_pitching (
    season   integer not null,
    playerID varchar not null,
    stint    integer not null,
    teamID   varchar not null,
    lgID     varchar not null,
    W        integer,
    L        integer,
    G        integer,
    GS       integer,
    CG       integer,
    SHO      integer,
    SV       integer,
    IPouts   integer,
    H        integer,
    ER       integer,
    HR       integer,
    BB       integer,
    SO       integer,
    BAOpp    double,
    ERA      double,
    IBB      integer,
    WP       integer,
    HBP      integer,
    BK       integer,
    BFP      integer,
    GF       integer,
    R        integer,
    SH       integer,
    SF       integer,
    GIDP     integer,
    _loaded_at timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (season, playerID, stint)
);
