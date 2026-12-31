-- staging.unmatched_ids: every player still on a temporary ID (docs/INGEST_DESIGN.md).
-- Grain: one row per player per season. Key: (season, mlb_id).
-- Only for seasons Retrosheet hasn't published. A temporary ID is normal then, not an error.
-- step_reached is how far the matching got: 'register' means the Chadwick Register has no
-- Retrosheet ID for the player. The later steps need Retrosheet's season.
create or replace table staging.unmatched_ids as
with batting as (
    select season, player_id, count(*) as games, sum(plate_appearances) as plate_appearances
    from staging.mlb_batting
    group by season, player_id
),

pitching as (
    select season, player_id, sum(outs_pitched) as outs_pitched
    from staging.mlb_pitching
    group by season, player_id
)

select
    b.season,
    l.mlb_id,
    b.player_id,
    l.player_name,
    'register' as step_reached,
    b.games,
    b.plate_appearances,
    coalesce(p.outs_pitched, 0) as outs_pitched
from batting as b
inner join staging.mlb_player_links as l on l.player_id = b.player_id and l.is_temporary
left join pitching as p on p.season = b.season and p.player_id = b.player_id
where b.season not in (select season from staging.retrosheet_games);
