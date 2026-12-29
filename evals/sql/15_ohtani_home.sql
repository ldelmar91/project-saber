-- What was Shohei Ohtani's wRC+ at home? Grain: one row.
-- wRC+ has no home or road version (context/metrics.md). This is the home line to offer instead.
with latest as (select max(season) as season from analytics.season_sources),

home as (
    select
        p.season,
        sum(p.plate_appearances) as plate_appearances,
        sum(p.at_bats) as at_bats,
        sum(p.hits) as hits,
        sum(p.singles) as singles,
        sum(p.doubles) as doubles,
        sum(p.triples) as triples,
        sum(p.home_runs) as home_runs,
        sum(p.walks) as walks,
        sum(p.walks) - sum(p.intentional_walks) as unintentional_walks,
        sum(p.hit_by_pitch) as hit_by_pitch,
        sum(p.sacrifice_flies) as sacrifice_flies
    from analytics.fct_plays as p
    join latest on p.season = latest.season
    where p.batter_id = 'ohtas001' and p.is_bottom
    group by p.season
)

select
    h.plate_appearances,
    round(
        (
            c.walk_weight * h.unintentional_walks + c.hit_by_pitch_weight * h.hit_by_pitch
            + c.single_weight * h.singles + c.double_weight * h.doubles
            + c.triple_weight * h.triples + c.home_run_weight * h.home_runs
        ) / (h.at_bats + h.unintentional_walks + h.sacrifice_flies + h.hit_by_pitch),
        3
    ) as woba,
    round(
        (h.hits + h.walks + h.hit_by_pitch)
            / (h.at_bats + h.walks + h.hit_by_pitch + h.sacrifice_flies)
        + (h.singles + 2 * h.doubles + 3 * h.triples + 4 * h.home_runs) / h.at_bats,
        3
    ) as ops
from home as h
join analytics.season_constants as c on c.season = h.season
