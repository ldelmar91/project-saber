-- staging.chadwick_people: one person's ID in each source.
-- Grain: one row per person who has a Retrosheet ID. Key: retrosheet_id.
-- Source: raw.chadwick_people. Drops people without a Retrosheet ID (minor league, college and
-- foreign players), because players are keyed on it. That leaves about 5% of the register.
create or replace table staging.chadwick_people as
select
    key_retro as retrosheet_id,
    key_mlbam as mlb_id,
    key_fangraphs as fangraphs_id,
    key_bbref as bbref_id
from raw.chadwick_people
where key_retro is not null;
