-- analytics.dim_players: one player's name, IDs in each source and basic facts.
-- Grain: one row per player with a batting, pitching or fielding line in a loaded season.
-- Key: player_id (the Retrosheet ID, or a temporary 'mlb:' ID). Join on IDs, never on names: in 2025 two players are
-- called Max Muncy.
-- Sources: Lahman for names and facts, the Chadwick Register for MLB and FanGraphs IDs.
-- In a season Retrosheet hasn't published, MLB's box scores add the players Lahman's seasons
-- lack. Lahman's people file still gives their facts if they played before. A newcomer has only
-- his names, IDs and birth date.
create or replace table analytics.dim_players as
with season_players as (
    select lahman_player_id from staging.lahman_batting
    union
    select lahman_player_id from staging.lahman_pitching
    union
    select lahman_player_id from staging.lahman_fielding
),

lahman_players as (
    -- Left joins, so a player with a missing ID shows up with nulls and fails the data tests
    -- instead of disappearing.
    select
        p.retrosheet_id as player_id,
        s.lahman_player_id,
        c.mlb_id,
        c.fangraphs_id,
        p.bbref_id,
        concat_ws(' ', p.first_name, p.last_name) as player_name,
        p.first_name,
        p.last_name,
        p.bats,  -- L, R or B (both)
        p.throws,
        p.height_inches,
        p.weight_pounds,
        p.birth_date,
        p.birth_country,
        p.debut_date
    from season_players as s
    left join staging.lahman_people as p on p.lahman_player_id = s.lahman_player_id
    left join staging.chadwick_people as c on c.retrosheet_id = p.retrosheet_id
),

-- Every pitcher has a batting line too, so these are all the season's players.
in_season_players as (
    select distinct l.*
    from staging.mlb_batting as b
    inner join staging.mlb_player_links as l on l.player_id = b.player_id
    where b.season not in (select season from staging.retrosheet_games)
        and b.player_id not in (
            select player_id from lahman_players where player_id is not null
        )
)

select * from lahman_players
union all by name
select
    i.player_id,
    p.lahman_player_id,
    i.mlb_id,
    i.fangraphs_id,
    i.bbref_id,
    coalesce(nullif(concat_ws(' ', p.first_name, p.last_name), ''), i.player_name) as player_name,
    coalesce(p.first_name, i.first_name) as first_name,
    coalesce(p.last_name, i.last_name) as last_name,
    p.bats,
    p.throws,
    p.height_inches,
    p.weight_pounds,
    coalesce(p.birth_date, i.birth_date) as birth_date,
    p.birth_country,
    p.debut_date
from in_season_players as i
left join staging.lahman_people as p on p.bbref_id = i.bbref_id;
