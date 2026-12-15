-- staging.lahman_people: names, biographical facts and IDs.
-- Grain: one row per person, all seasons. Key: lahman_player_id.
-- retrosheet_id is not unique across all seasons, so never join on it here. analytics.dim_players
-- is safe, because it holds only players in a loaded season.
-- Source: raw.lahman_people. Leaves out finalGame, which is blank for players still active.
create or replace table staging.lahman_people as
select
    playerID as lahman_player_id,
    retroID as retrosheet_id,
    bbrefID as bbref_id,
    nameFirst as first_name,
    nameLast as last_name,
    bats,
    throws,
    height as height_inches,
    weight as weight_pounds,
    -- Null when any part of the date is unknown.
    make_date(birthYear, birthMonth, birthDay) as birth_date,
    birthCountry as birth_country,
    debut as debut_date
from raw.lahman_people;
