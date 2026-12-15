-- raw.lahman_fielding: one player's regular-season fielding at one position for one team,
-- from Fielding.csv. Grain: one row per player per stint per position.
-- Key: (season, playerID, stint, POS). PB, WP, SB and CS are filled in only for catchers.
-- Column names match the file, except that yearID is season. A blank is null, never 0.
create table if not exists raw.lahman_fielding (
    season   integer not null,
    playerID varchar not null,
    stint    integer not null,
    teamID   varchar not null,
    lgID     varchar not null,
    POS      varchar not null,
    G        integer,
    GS       integer,
    InnOuts  integer,
    PO       integer,
    A        integer,
    E        integer,
    DP       integer,
    PB       integer,
    WP       integer,
    SB       integer,
    CS       integer,
    ZR       integer,
    _loaded_at timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (season, playerID, stint, POS)
);
