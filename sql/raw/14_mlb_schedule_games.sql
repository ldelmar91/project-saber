-- raw.mlb_schedule_games: one finished regular-season game, from the cached MLB schedule.
-- Grain: one row per game. Key: game_pk (MLB's game ID, which Savant also uses).
-- Only for matching game IDs, never a source of stats. The scores are here to check each match.
create table if not exists raw.mlb_schedule_games (
    season        integer not null,
    game_pk       integer primary key,
    official_date date    not null,  -- the day a suspended game started
    game_number   integer not null,  -- 1 for a single game, 1 or 2 in a doubleheader
    home_team_id  integer not null,  -- MLB's numeric team ID
    away_team_id  integer not null,
    home_score    integer,
    away_score    integer,
    _loaded_at    timestamp not null default (now() at time zone 'utc')  -- audit only
);
