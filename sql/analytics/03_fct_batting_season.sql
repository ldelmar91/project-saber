-- analytics.fct_batting_season: one player's regular-season batting totals for one team.
-- Grain: one row per player per stint. Key: (season, player_id, stint). A stint is one stretch
-- with one team, so add up a traded player's rows for the full season.
-- Counts only: calculate rates such as AVG from summed counts. Source: Lahman.
-- plate_appearances is AB + BB + HBP + SH + SF, because Lahman has no such column. It misses
-- times reached on interference: 88 in all of 2025.
create or replace table analytics.fct_batting_season as
select
    b.season,
    p.player_id,
    b.stint,
    t.team_id,
    b.league,
    b.games,
    b.at_bats + b.walks + b.hit_by_pitch + b.sacrifice_hits + b.sacrifice_flies
        as plate_appearances,
    b.at_bats,
    b.runs,
    b.hits,
    b.doubles,
    b.triples,
    b.home_runs,
    b.runs_batted_in,
    b.stolen_bases,
    b.caught_stealing,
    b.walks,
    b.intentional_walks,
    b.strikeouts,
    b.hit_by_pitch,
    b.sacrifice_hits,
    b.sacrifice_flies,
    b.grounded_into_double_plays
from staging.lahman_batting as b
left join analytics.dim_players as p on p.lahman_player_id = b.lahman_player_id
left join analytics.dim_teams as t
    on t.season = b.season and t.lahman_team_id = b.lahman_team_id;
