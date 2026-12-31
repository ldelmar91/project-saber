-- analytics.league_baselines: the average hitting that wRC+ compares a batter with.
-- Grain: one row per season and league (AL or NL). Key: (season, league).
-- wrc_per_plate_appearance is weighted runs created per plate appearance by every batter on that
-- league's teams, over the season's loaded games and with no park adjustment. wRC+ divides by it.
-- Has no row for a season without FanGraphs' constants.
-- Source: the batting game lines, with FanGraphs' constants. While a season is in progress it is the
-- average so far.
create or replace table analytics.league_baselines as
with batting as (
    select
        p.season,
        t.league,
        sum(p.at_bats) as at_bats,
        sum(p.walks) - sum(p.intentional_walks) as unintentional_walks,
        sum(p.hit_by_pitch) as hit_by_pitch,
        sum(p.sacrifice_flies) as sacrifice_flies,
        sum(p.hits - p.doubles - p.triples - p.home_runs) as singles,
        sum(p.doubles) as doubles,
        sum(p.triples) as triples,
        sum(p.home_runs) as home_runs
    from analytics.fct_batting_game as p
    inner join analytics.dim_teams as t
        on t.season = p.season and t.team_id = p.team_id
    group by p.season, t.league
),

league_averages as (
    select
        b.season,
        b.league,
        (
            c.walk_weight * b.unintentional_walks
            + c.hit_by_pitch_weight * b.hit_by_pitch
            + c.single_weight * b.singles
            + c.double_weight * b.doubles
            + c.triple_weight * b.triples
            + c.home_run_weight * b.home_runs
        ) / nullif(b.at_bats + b.unintentional_walks + b.sacrifice_flies + b.hit_by_pitch, 0)
            as woba,
        c.league_woba,
        c.woba_scale,
        c.runs_per_plate_appearance
    from batting as b
    inner join analytics.season_constants as c on c.season = b.season
)

select
    season,
    league,
    (woba - league_woba) / woba_scale + runs_per_plate_appearance as wrc_per_plate_appearance
from league_averages;
