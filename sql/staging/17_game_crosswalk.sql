-- staging.game_crosswalk: Retrosheet's and MLB's IDs for the same game.
-- Grain: one row per matched game. Key: game_id, and game_pk is unique too.
-- Use it to put game_id on Savant data, which only has game_pk. A game that didn't match
-- exactly one other game is left out; staging.game_matches says why.
create or replace table staging.game_crosswalk as
select
    season,
    game_id,
    game_pk
from staging.game_matches
where match_status = 'matched';
