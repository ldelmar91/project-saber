-- How did Juan Soto hit in June? Grain: one row.
with latest as (select max(season) as season from analytics.season_sources)
select
    p.player_name,
    sum(b.plate_appearances) as plate_appearances,
    sum(b.home_runs) as home_runs,
    round(sum(b.hits) / sum(b.at_bats), 3) as batting_average,
    round(
        (sum(b.hits) + sum(b.walks) + sum(b.hit_by_pitch))
        / (sum(b.at_bats) + sum(b.walks) + sum(b.hit_by_pitch) + sum(b.sacrifice_flies)),
        3
    ) as on_base_percentage,
    round(
        (sum(b.hits) + sum(b.doubles) + 2 * sum(b.triples) + 3 * sum(b.home_runs))
        / sum(b.at_bats),
        3
    ) as slugging_percentage
from analytics.fct_batting_game as b
join latest on b.season = latest.season
join analytics.dim_players as p on p.player_id = b.player_id
where b.player_id = 'sotoj001' and month(b.game_date) = 6
group by p.player_name
