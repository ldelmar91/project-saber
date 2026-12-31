-- raw.boxscore_team: one team's totals in one game, from the boxscore endpoint.
-- Grain: one row per team per game. Key: (game_pk, team_id).
-- Runs, hits and left_on_base are batting totals; errors is the fielding total.
-- left_on_base adds up each batter's figure, so it isn't the team's left on base. Don't use it.
create table if not exists raw.boxscore_team (
    completed_date date      not null,
    official_date  date      not null,
    game_pk        integer   not null,
    team_id        integer   not null,
    side           varchar   not null check (side in ('away', 'home')),
    team_name      varchar   not null,
    abbreviation   varchar   not null,
    league_id      integer   not null,
    league_name    varchar   not null,
    division_id    integer   not null,
    division_name  varchar   not null,
    runs           integer   not null,
    hits           integer   not null,
    left_on_base   integer   not null,
    errors         integer   not null,
    _loaded_at     timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (game_pk, team_id)
);
