-- staging.lahman_teams: one team's names, codes, final record and totals for one season.
-- Grain: one row per team per season. Key: (season, team_id); (season, lahman_team_id) is
-- unique too. team_id is Retrosheet's code, which keys teams everywhere in analytics.
-- Source: raw.lahman_teams. Renames columns, spells out divisions, and turns Y/N into booleans.
-- Leaves out the ERA and FP rates, which are calculated from counts when queried.
create or replace table staging.lahman_teams as
select
    season,
    teamIDretro as team_id,
    teamID as lahman_team_id,
    teamIDBR as bbref_team_id,
    franchID as franchise_id,
    name as team_name,
    lgID as league,
    case divID when 'E' then 'East' when 'C' then 'Central' when 'W' then 'West' else divID end
        as division,
    park as ballpark,
    attendance as home_attendance,
    BPF as batting_park_factor,
    PPF as pitching_park_factor,
    Rank as division_rank,
    DivWin = 'Y' as won_division,
    WCWin = 'Y' as won_wild_card,
    LgWin = 'Y' as won_league,
    WSWin = 'Y' as won_world_series,
    G as games,
    Ghome as home_games,
    W as wins,
    L as losses,
    R as runs,
    AB as at_bats,
    H as hits,
    "2B" as doubles,
    "3B" as triples,
    HR as home_runs,
    BB as walks,
    SO as strikeouts,
    SB as stolen_bases,
    CS as caught_stealing,
    HBP as hit_by_pitch,
    SF as sacrifice_flies,
    CG as complete_games,
    SHO as shutouts,
    SV as saves,
    IPouts as outs_pitched,
    HA as hits_allowed,
    RA as runs_allowed,
    ER as pitcher_earned_runs,
    HRA as home_runs_allowed,
    BBA as walks_allowed,
    SOA as pitcher_strikeouts,
    E as errors,
    DP as double_plays
from raw.lahman_teams;
