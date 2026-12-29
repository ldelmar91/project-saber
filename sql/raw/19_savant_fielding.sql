-- raw.savant_fielding: Savant's fielding runs for one player, position and day.
-- Grain: one row per day, player and position. Key: (game_date, id, position).
-- Both games of a doubleheader share a row. Column names match the file, except season and
-- game_date, which come from the file's name. The cached file keeps the columns left out here.
create table if not exists raw.savant_fielding (
    season        integer not null,
    game_date     date not null,
    id            integer not null,  -- MLB player ID
    position      integer not null,  -- 2 is catcher, 9 is right field
    range_runs    double,
    arm_runs      double,
    throwing_runs double,  -- catchers only, as is blocking_runs
    blocking_runs double,
    outs_total    integer,
    _loaded_at    timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (game_date, id, position)
);
