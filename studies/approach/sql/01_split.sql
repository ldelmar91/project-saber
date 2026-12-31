-- Splits the study's hitters into a building half and a held-back half (PLAN.md §6).
-- Grain: one row per hitter with enough pitches in the season. Key: player_id.
-- Parameters: $season, $min_pitches, $phrase (scrambles the order), $example_ids (hitters who must
-- be in the building half).
--
-- It reads who batted, how many pitches they saw and which side they bat from, never a result.
-- Every pitch counts here, including the few kinds that scoring leaves out.
with hitters as (
    select batter_id as player_id, count(*) as pitches
    from analytics.fct_pitches
    where season = $season
    group by batter_id
    having count(*) >= $min_pitches
),

described as (
    select
        h.player_id,
        p.bats,
        h.pitches,
        -- Thirds of all the hitters together, not of each batting side.
        ntile(3) over (order by h.pitches, h.player_id) as pitches_third,
        list_contains($example_ids, h.player_id) as is_example,
        sha256(h.player_id || ':' || $phrase) as scrambled_code
    from hitters as h
    left join analytics.dim_players as p on p.player_id = h.player_id
),

ranked as (
    select
        *,
        -- Examples come first in their group, so they fill building places before anyone else.
        row_number() over (
            partition by bats, pitches_third order by is_example desc, scrambled_code
        ) as place_in_group,
        count(*) over (partition by bats, pitches_third) as group_size,
        count(*) over (order by bats, pitches_third) as hitters_so_far
    from described
),

sized as (
    select
        *,
        -- Half of each group. When a group has an odd number, the extra place goes to the building
        -- half, then the held-back half, and so on, so the two halves end up the same size.
        (hitters_so_far + 1) // 2 - (hitters_so_far - group_size + 1) // 2 as building_places
    from ranked
)

select
    player_id,
    bats,
    pitches,
    pitches_third,
    is_example,
    if(place_in_group <= building_places, 'building', 'held_back') as half
from sized
order by player_id;
