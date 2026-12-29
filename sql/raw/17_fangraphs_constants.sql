-- raw.fangraphs_constants: one season's league averages and weights, from FanGraphs' Guts page.
-- Grain: one row per season. Key: season.
-- Holds only what wOBA, wRC+ and FIP use. The cached file keeps the rest, such as runs per win.
-- Column names match the file, except that Season is season.
create table if not exists raw.fangraphs_constants (
    season     integer not null,
    wOBA       double,
    wOBAScale  double,
    wBB        double,
    wHBP       double,
    w1B        double,
    w2B        double,
    w3B        double,
    wHR        double,
    "R/PA"     double,
    cFIP       double,
    _loaded_at timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (season)
);
