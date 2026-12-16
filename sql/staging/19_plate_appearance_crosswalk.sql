-- staging.plate_appearance_crosswalk: Savant's and Retrosheet's numbers for one plate appearance.
-- Grain: one row per completed plate appearance. Key: (game_id, at_bat_number), and
-- (game_id, play_number) is unique too. play_number is the play that ended it.
-- The sources number things differently, but both are in order, so the first plate appearance of
-- a game in one is the first in the other. A game where the counts differ is left out, because
-- one extra plate appearance would shift all the later ones.
create or replace table staging.plate_appearance_crosswalk as
with savant as (
    select
        game_id,
        at_bat_number,
        row_number() over (partition by game_id order by at_bat_number) as position,
        count(*) over (partition by game_id) as plate_appearances
    from staging.savant_pitches
    where plate_appearance_result <> 'truncated_pa'
),
retrosheet as (
    select
        game_id,
        play_number,
        row_number() over (partition by game_id order by play_number) as position,
        count(*) over (partition by game_id) as plate_appearances
    from staging.retrosheet_plays
    where plate_appearances = 1
)
select
    s.game_id,
    s.at_bat_number,
    r.play_number
from savant as s
inner join retrosheet as r using (game_id, position, plate_appearances);
