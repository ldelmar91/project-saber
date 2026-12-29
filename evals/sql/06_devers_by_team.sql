-- What did Rafael Devers do for each of his teams? Grain: one row per team, in order.
with latest as (select max(season) as season from analytics.season_sources)
select
    t.team_name,
    b.games,
    b.plate_appearances,
    b.home_runs,
    round(b.hits / b.at_bats, 3) as batting_average,
    round(
        (b.hits + b.walks + b.hit_by_pitch)
        / (b.at_bats + b.walks + b.hit_by_pitch + b.sacrifice_flies),
        3
    ) as on_base_percentage,
    round(
        (b.hits + b.doubles + 2 * b.triples + 3 * b.home_runs) / b.at_bats, 3
    ) as slugging_percentage
from analytics.fct_batting_season_totals as b
join latest on b.season = latest.season
join analytics.dim_teams as t on t.season = b.season and t.team_id = b.team_id
where b.player_id = 'dever001'
order by b.team_order
