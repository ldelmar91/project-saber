-- discipline: how often each scored hitter chased and missed in one game. Stage 2 uses chase rate
-- and whiff rate as the simple method that the approach score has to beat (PLAN.md §7).
-- Grain and key: as games, (player_id, game_id).
-- Chase rate = sum(chases) / sum(outside_pitches). Whiff rate = sum(misses) / sum(swings).
create or replace table discipline as
with marked as (
    select
        *,
        -- Columns and rows 3 to 5 of the grid are the strike zone.
        not (grid_column between 3 and 5 and grid_row between 3 and 5) as is_outside
    from pitches
    where is_scored
)

select
    batter_id as player_id,
    game_id,
    min(game_date) as game_date,
    count(*) filter (where is_outside) as outside_pitches,
    count(*) filter (where is_outside and is_swing) as chases,
    count(*) filter (where is_swing) as swings,
    count(*) filter (where is_miss) as misses
from marked
group by batter_id, game_id
order by player_id, game_date, game_id;
