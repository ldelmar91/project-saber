-- analytics.fct_team_season: one team's final record and regular-season totals.
-- Grain: one row per team per season. Key: (season, team_id). Names, leagues and divisions are
-- in dim_teams.
-- pitcher_earned_runs adds up the team's pitchers. Retrosheet's team_earned_runs by game can be
-- lower, so the two are not expected to match (design doc section 5).
-- won_wild_card means the team earned a wild card spot. won_league and won_world_series are the
-- only postseason results here. Counts only. Source: Lahman.
create or replace table analytics.fct_team_season as
select
    season,
    team_id,
    home_attendance,
    division_rank,
    won_division,
    won_wild_card,
    won_league,
    won_world_series,
    games,
    home_games,
    wins,
    losses,
    runs,
    at_bats,
    hits,
    doubles,
    triples,
    home_runs,
    walks,
    strikeouts,
    stolen_bases,
    caught_stealing,
    hit_by_pitch,
    sacrifice_flies,
    complete_games,
    shutouts,
    saves,
    outs_pitched,
    hits_allowed,
    runs_allowed,
    pitcher_earned_runs,
    home_runs_allowed,
    walks_allowed,
    pitcher_strikeouts,
    errors,
    double_plays
from staging.lahman_teams;
