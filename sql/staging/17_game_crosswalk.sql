-- staging.game_crosswalk: the warehouse's and MLB's IDs for the same game.
-- Grain: one row per matched game. Key: game_id, and game_pk is unique too.
-- Use it to put game_id on Savant data, which only has game_pk. A game that didn't match
-- exactly one other game is left out; staging.game_matches says why.
-- A season Retrosheet hasn't published needs no matching: its game_id is made from game_pk, as in
-- staging.mlb_games.
create or replace table staging.game_crosswalk as
select
    season,
    game_id,
    game_pk
from staging.game_matches
where match_status = 'matched'
union all
select
    year(official_date)::integer,
    'mlb:' || game_pk,
    game_pk
from raw.schedule_games
where year(official_date) not in (select season from staging.retrosheet_games);
