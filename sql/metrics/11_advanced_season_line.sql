-- metrics.advanced_season_line: FanGraphs' fWAR, wOBA, wRC+ and FIP for whole seasons.
-- Grain: one row per season and player, with all teams combined (FanGraphs doesn't split them).
-- Key: (season, player_id).
-- Params: $first_season, $last_season (inclusive).
-- Source: FanGraphs (fct_advanced_batting_season and fct_advanced_pitching_season), as
-- published. fwar is batting plus pitching, so a two-way player's WAR is his total. woba and
-- wrc_plus are null for players who never batted, fip for players who never pitched.
-- plate_appearances and outs_pitched come from the season totals tables (counts_source names
-- which), for context and qualifying; FanGraphs supplies no counts here. earned_run_average and
-- innings_pitched come from those tables too, beside FIP (decision 11): ERA is not FanGraphs'.
-- Shown as FanGraphs shows them: fWAR one place, wOBA three, wRC+ whole, FIP two.
with batting as (
    select * from analytics.fct_advanced_batting_season
    where season between $first_season and $last_season
),

pitching as (
    select * from analytics.fct_advanced_pitching_season
    where season between $first_season and $last_season
),

advanced as (
    select
        coalesce(b.season, p.season) as season,
        coalesce(b.player_id, p.player_id) as player_id,
        b.fwar as batting_fwar,
        p.fwar as pitching_fwar,
        b.woba,
        b.wrc_plus,
        p.fip
    from batting as b
    full join pitching as p on p.season = b.season and p.player_id = b.player_id
),

stints as (
    select
        season, player_id, team_id, team_order, source, plate_appearances, 0 as outs_pitched,
        0 as earned_runs
    from analytics.fct_batting_season_totals
    where season between $first_season and $last_season
    union all
    select season, player_id, team_id, team_order, source, 0, outs_pitched, earned_runs
    from analytics.fct_pitching_season_totals
    where season between $first_season and $last_season
),

team_stints as (
    select
        s.season, s.player_id, s.team_id, min(s.team_order) as team_order,
        any_value(s.source) as source,
        sum(s.plate_appearances) as plate_appearances, sum(s.outs_pitched) as outs_pitched,
        sum(s.earned_runs) as earned_runs,
        any_value(t.team_name) as team_name, any_value(t.bbref_team_id) as team_code
    from stints as s
    left join analytics.dim_teams as t on t.season = s.season and t.team_id = s.team_id
    group by s.season, s.player_id, s.team_id
),

counts as (
    select
        season, player_id, any_value(source) as counts_source,
        string_agg(coalesce(team_name, team_id), ', ' order by team_order) as teams,
        string_agg(coalesce(team_code, team_id), ', ' order by team_order) as team_codes,
        sum(plate_appearances) as plate_appearances, sum(outs_pitched) as outs_pitched,
        sum(earned_runs) as earned_runs
    from team_stints
    group by season, player_id
)

select
    a.season, a.player_id, p.player_name, c.teams, c.team_codes,
    round(a.batting_fwar, 1) as batting_fwar,
    round(a.pitching_fwar, 1) as pitching_fwar,
    round(
        if(
            a.batting_fwar is null and a.pitching_fwar is null,
            null,
            coalesce(a.batting_fwar, 0) + coalesce(a.pitching_fwar, 0)
        ),
        1
    ) as fwar,
    round(a.woba, 3) as woba,
    round(a.wrc_plus)::integer as wrc_plus,
    round(a.fip, 2) as fip,
    round(27 * c.earned_runs / nullif(c.outs_pitched, 0), 2) as earned_run_average,
    c.plate_appearances, c.outs_pitched,
    (nullif(c.outs_pitched, 0) // 3)::varchar || '.' || (c.outs_pitched % 3)::varchar
        as innings_pitched,
    c.counts_source,
    'fangraphs' as source
from advanced as a
left join analytics.dim_players as p on p.player_id = a.player_id
left join counts as c on c.season = a.season and c.player_id = a.player_id
order by a.season, p.player_name, a.player_id
