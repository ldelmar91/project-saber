-- raw.fangraphs_batting: one player's regular-season line from the FanGraphs batting leaderboard.
-- Grain: one row per player, with all teams combined. Key: (season, playerid).
-- Holds only what we use from the file's 475 columns: IDs, published metrics, and counts for
-- checking against Lahman. To use another column, add it here and load again.
-- Column names match the file, except that Season is season. A blank is null, never 0.
create table if not exists raw.fangraphs_batting (
    season     integer not null,
    playerid   varchar not null,  -- text, like key_fangraphs in the Chadwick Register
    xMLBAMID   integer,
    PlayerName varchar,
    G          integer,
    PA         integer,
    HR         integer,
    BB         integer,
    SO         integer,
    WAR        double,
    wOBA       double,
    "wRC+"     double,
    _loaded_at timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (season, playerid)
);
