-- staging.lahman_batting: one player's regular-season batting for one team.
-- Grain: one row per player per stint. Key: (season, lahman_player_id, stint).
-- Source: raw.lahman_batting. Renames columns only; IDs are translated in analytics.
create or replace table staging.lahman_batting as
select
    season,
    playerID as lahman_player_id,
    stint,
    teamID as lahman_team_id,
    lgID as league,
    G as games,
    AB as at_bats,
    R as runs,
    H as hits,
    "2B" as doubles,
    "3B" as triples,
    HR as home_runs,
    RBI as runs_batted_in,
    SB as stolen_bases,
    CS as caught_stealing,
    BB as walks,
    IBB as intentional_walks,
    SO as strikeouts,
    HBP as hit_by_pitch,
    SH as sacrifice_hits,
    SF as sacrifice_flies,
    GIDP as grounded_into_double_plays
from raw.lahman_batting;
