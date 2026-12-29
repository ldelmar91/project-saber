-- raw.savant_baserunning: Savant's baserunning runs for one player's whole season.
-- Grain: one row per season and player. Key: (season, player_id).
-- Column names match the file, except season. Savant has no dates for these.
create table if not exists raw.savant_baserunning (
    season         integer not null,
    player_id      integer not null,  -- MLB player ID
    runner_runs_XB double,            -- extra bases taken, not steals
    _loaded_at     timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (season, player_id)
);
