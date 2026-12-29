-- raw.fangraphs_constants: one season's league averages and weights, from FanGraphs' Guts page.
-- Grain: one row per season. Key: season.
-- Holds what wOBA, wRC+, FIP and WAR use. The cached file keeps the rest.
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
-- Added for WAR. A database made before then gets them here, empty until FanGraphs is loaded again.
alter table raw.fangraphs_constants add column if not exists "R/W" double;
alter table raw.fangraphs_constants add column if not exists runSB double;
alter table raw.fangraphs_constants add column if not exists runCS double;
