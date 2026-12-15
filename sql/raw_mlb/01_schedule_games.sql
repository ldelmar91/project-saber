-- raw.schedule_games: one completed game, from the schedule endpoint.
-- Grain: one row per game. Key: game_pk.
-- completed_date is the day the game finished (the load date). It differs from official_date
-- only for suspended games, whose row comes from the listing on the day they resumed.
-- leagueRecord is left out on purpose: its as-of date is unverified.
create table if not exists raw.schedule_games (
    completed_date    date      not null,
    official_date     date      not null,
    game_pk           integer   primary key,
    game_date         timestamp not null,  -- start time in UTC (resume time if suspended)
    resumed_from_date date,                -- only set for suspended games
    game_type         varchar   not null,
    double_header     varchar   not null,
    game_number       integer   not null,
    day_night         varchar,
    scheduled_innings integer,
    detailed_state    varchar   not null,
    venue_id          integer,
    venue_name        varchar,
    away_team_id      integer   not null,
    home_team_id      integer   not null,
    away_score        integer   not null,
    home_score        integer   not null,
    _loaded_at        timestamp not null default (now() at time zone 'utc')  -- audit only
);
