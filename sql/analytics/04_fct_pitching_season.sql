-- analytics.fct_pitching_season: one player's regular-season pitching totals for one team.
-- Grain: one row per player per stint. Key: (season, player_id, stint). A stint is one stretch
-- with one team, so add up a traded player's rows for the full season.
-- Counts only: ERA is 27 * sum(earned_runs) / sum(outs_pitched). Innings are outs_pitched / 3.
-- Source: Lahman.
create or replace table analytics.fct_pitching_season as
select
    b.season,
    p.player_id,
    b.stint,
    t.team_id,
    b.league,
    b.games,
    b.games_started,
    b.games_finished,
    b.complete_games,
    b.shutouts,
    b.wins,
    b.losses,
    b.saves,
    b.outs_pitched,
    b.batters_faced,
    b.hits_allowed,
    b.runs_allowed,
    b.earned_runs,
    b.home_runs_allowed,
    b.walks_allowed,
    b.intentional_walks_allowed,
    b.pitcher_strikeouts,
    b.hit_batters,
    b.wild_pitches,
    b.balks,
    b.sacrifice_hits_allowed,
    b.sacrifice_flies_allowed,
    b.double_plays_induced
from staging.lahman_pitching as b
left join analytics.dim_players as p on p.lahman_player_id = b.lahman_player_id
left join analytics.dim_teams as t
    on t.season = b.season and t.lahman_team_id = b.lahman_team_id;
