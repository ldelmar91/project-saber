-- What did batters hit against Paul Skenes with two strikes? Grain: one row.
-- strikes is the count before the last pitch, so 2 means the at-bat ended with two strikes.
with latest as (select max(season) as season from analytics.season_sources)
select
    sum(p.at_bats) as at_bats,
    sum(p.hits) as hits,
    sum(p.plate_appearances) as plate_appearances,
    round(sum(p.hits) / sum(p.at_bats), 3) as batting_average
from analytics.fct_plays as p
join latest on p.season = latest.season
where p.pitcher_id = 'skenp001' and p.strikes = 2
