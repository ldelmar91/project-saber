-- staging.mlb_player_links: the player_id for each MLB player with a box score line.
-- Grain: one row per player. Key: mlb_id, and player_id is unique too.
-- player_id is the Retrosheet ID, or 'mlb:' and the MLB ID for a player the Chadwick Register
-- doesn't link yet (docs/INGEST_DESIGN.md, rule 3). A rookie usually has no Retrosheet ID until
-- after the season. player_name is the newest box score's. The other facts are the register's.
create or replace table staging.mlb_player_links as
with box_scores as (
    select player_id as mlb_id, full_name, completed_date, game_pk from raw.boxscore_batting
    union all
    select player_id, full_name, completed_date, game_pk from raw.boxscore_pitching
),

players as (
    select mlb_id, max_by(full_name, (completed_date, game_pk)) as player_name
    from box_scores
    group by mlb_id
)

select
    p.mlb_id,
    coalesce(c.key_retro, 'mlb:' || p.mlb_id) as player_id,
    c.key_retro is null as is_temporary,
    p.player_name,
    c.name_first as first_name,
    c.name_last as last_name,
    c.key_fangraphs as fangraphs_id,
    c.key_bbref as bbref_id,
    make_date(c.birth_year, c.birth_month, c.birth_day) as birth_date
from players as p
left join raw.chadwick_people as c on c.key_mlbam = p.mlb_id;
