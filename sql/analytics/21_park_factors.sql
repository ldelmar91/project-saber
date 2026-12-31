-- analytics.park_factors: how much a team's ballpark raises or lowers scoring.
-- Grain: one row per season and team. Key: (season, team_id).
-- park_factor is a ratio over five years: 1 is neutral, 1.12 raises runs by 12%. It is already
-- halved, because a team plays half its games at home. So it suits all of a player's games, and
-- is wrong for his home games alone or his road games alone. fip_park_factor is the same for FIP,
-- which parks change less; only pitcher WAR uses it.
-- FanGraphs gives only nicknames, so this finds the team whose Lahman name contains it, such as
-- Red Sox in Boston Red Sox. An unmatched team keeps its row, with a null team_id.
-- published_season is the season FanGraphs published them for, chosen as in season_constants.
-- Source: FanGraphs.
create or replace table analytics.park_factors as
with published as (
    select distinct season from staging.fangraphs_park_factors
),

seasons as (
    select season, season as published_season
    from published
    union all
    select g.season, max(p.season)
    from (select distinct season from staging.mlb_games) as g
    inner join published as p on p.season < g.season
    where g.season not in (select season from staging.retrosheet_games)
        and g.season not in (select season from published)
    group by g.season
)

select
    s.season,
    t.team_id,
    s.published_season,
    f.park_factor,
    f.fip_park_factor
from seasons as s
inner join staging.fangraphs_park_factors as f on f.season = s.published_season
left join analytics.dim_teams as t
    on t.season = s.season and contains(t.team_name, f.team_nickname);
