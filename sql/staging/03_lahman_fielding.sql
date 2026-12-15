-- staging.lahman_fielding: one player's regular-season fielding at one position for one team.
-- Grain: one row per player per stint per position.
-- Key: (season, lahman_player_id, stint, position).
-- Source: raw.lahman_fielding. Renames columns. The last four are filled in only for catchers.
-- Left, center and right field are combined as OF. Leaves out ZR, which is always blank.
create or replace table staging.lahman_fielding as
select
    season,
    playerID as lahman_player_id,
    stint,
    POS as position,
    teamID as lahman_team_id,
    lgID as league,
    G as games,
    GS as games_started,
    InnOuts as outs_played,
    PO as putouts,
    A as assists,
    E as errors,
    DP as double_plays,
    PB as passed_balls,
    WP as wild_pitches,
    SB as stolen_bases_allowed,
    CS as runners_caught_stealing
from raw.lahman_fielding;
