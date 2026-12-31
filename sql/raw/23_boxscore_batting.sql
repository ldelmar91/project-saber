-- raw.boxscore_batting: one player's batting line in one game, from the boxscore endpoint.
-- Grain: one row per player per game, only for players with a batting line.
-- Key: (game_pk, player_id).
-- Per-game stats only. seasonStats is never loaded: its as-of date is unverified.
create table if not exists raw.boxscore_batting (
    completed_date           date      not null,
    official_date            date      not null,
    game_pk                  integer   not null,
    team_id                  integer   not null,
    player_id                integer   not null,
    full_name                varchar   not null,
    position                 varchar,  -- abbreviation, such as SS
    batting_order            integer,  -- 300 = third starter, 301 = first substitute in that spot
    games_played             integer   not null,
    plate_appearances        integer   not null,
    at_bats                  integer   not null,
    runs                     integer   not null,
    hits                     integer   not null,
    doubles                  integer   not null,
    triples                  integer   not null,
    home_runs                integer   not null,
    total_bases              integer   not null,
    rbi                      integer   not null,
    base_on_balls            integer   not null,
    intentional_walks        integer   not null,
    strike_outs              integer   not null,
    hit_by_pitch             integer   not null,
    sac_flies                integer   not null,
    sac_bunts                integer   not null,
    stolen_bases             integer   not null,
    caught_stealing          integer   not null,
    ground_into_double_play  integer   not null,
    catchers_interference    integer   not null,
    _loaded_at               timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (game_pk, player_id)
);
