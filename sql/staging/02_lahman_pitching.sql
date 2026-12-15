-- staging.lahman_pitching: one player's regular-season pitching for one team.
-- Grain: one row per player per stint. Key: (season, lahman_player_id, stint).
-- Source: raw.lahman_pitching. Renames columns; what a pitcher gives up is named *_allowed.
-- Leaves out the ERA and BAOpp rates, which are calculated from counts when queried.
create or replace table staging.lahman_pitching as
select
    season,
    playerID as lahman_player_id,
    stint,
    teamID as lahman_team_id,
    lgID as league,
    G as games,
    GS as games_started,
    GF as games_finished,
    CG as complete_games,
    SHO as shutouts,
    W as wins,
    L as losses,
    SV as saves,
    IPouts as outs_pitched,
    BFP as batters_faced,
    H as hits_allowed,
    R as runs_allowed,
    ER as earned_runs,
    HR as home_runs_allowed,
    BB as walks_allowed,
    IBB as intentional_walks_allowed,
    SO as pitcher_strikeouts,
    HBP as hit_batters,
    WP as wild_pitches,
    BK as balks,
    SH as sacrifice_hits_allowed,
    SF as sacrifice_flies_allowed,
    GIDP as double_plays_induced
from raw.lahman_pitching;
