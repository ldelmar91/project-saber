-- raw.boxscore_pitching: one player's pitching line in one game, from the boxscore endpoint.
-- Grain: one row per player per game, only for players who pitched. Key: (game_pk, player_id).
-- Innings are stored as outs (18 outs = 6 innings) because the source's "6.1" means 6 1/3.
-- Per-game stats only. seasonStats is never loaded: its as-of date is unverified.
create table if not exists raw.boxscore_pitching (
    completed_date           date      not null,
    official_date            date      not null,
    game_pk                  integer   not null,
    team_id                  integer   not null,
    player_id                integer   not null,
    full_name                varchar   not null,
    games_played             integer   not null,
    games_started            integer   not null,
    games_finished           integer   not null,
    complete_games           integer   not null,
    shutouts                 integer   not null,
    wins                     integer   not null,
    losses                   integer   not null,
    saves                    integer   not null,
    save_opportunities       integer   not null,
    holds                    integer   not null,
    blown_saves              integer   not null,
    outs                     integer   not null,
    batters_faced            integer   not null,
    number_of_pitches        integer   not null,
    strikes                  integer   not null,
    hits                     integer   not null,
    runs                     integer   not null,
    earned_runs              integer   not null,
    home_runs                integer   not null,
    base_on_balls            integer   not null,
    intentional_walks        integer   not null,
    strike_outs              integer   not null,
    hit_batsmen              integer   not null,
    wild_pitches             integer   not null,
    balks                    integer   not null,
    inherited_runners        integer   not null,
    inherited_runners_scored integer   not null,
    doubles                  integer   not null,  -- this and the rest are allowed by the pitcher
    triples                  integer   not null,
    sac_bunts                integer   not null,
    sac_flies                integer   not null,
    stolen_bases             integer   not null,
    caught_stealing          integer   not null,
    _loaded_at               timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (game_pk, player_id)
);
