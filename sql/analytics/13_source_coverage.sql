-- analytics.source_coverage: how much each source holds for a season, and the known gaps.
-- Grain: one row per season per source of stats. Key: (season, source). A season and source
-- with no row is not loaded. Check it before answering, and mention gaps that affect an answer.
-- stat_lines counts player lines: season lines for Lahman and
-- FanGraphs, game lines for Retrosheet, MLB and Savant (a batter or pitcher who saw a pitch).
-- unmatched_players have stats but no row in dim_players, so joining to it drops them.
-- unmatched_games are Savant games with no Retrosheet game, so their pitches have no game_id.
-- The game columns are null where they don't apply: Lahman and FanGraphs have no games, only
-- Retrosheet and MLB say which records exist, and only Savant's games need matching.
create or replace table analytics.source_coverage as
with player_lines as (
    select season, 'lahman' as source, lahman_player_id as source_player_id
    from staging.lahman_batting
    union all
    select season, 'lahman', lahman_player_id from staging.lahman_pitching
    union all
    select season, 'lahman', lahman_player_id from staging.lahman_fielding
    union all
    select season, 'retrosheet', player_id from staging.retrosheet_batting
    union all
    select season, 'retrosheet', player_id from staging.retrosheet_pitching
    union all
    select season, 'mlb', player_id from staging.mlb_batting
    union all
    select season, 'mlb', player_id from staging.mlb_pitching
    union all
    select season, 'fangraphs', fangraphs_id from staging.fangraphs_batting
    union all
    select season, 'fangraphs', fangraphs_id from staging.fangraphs_pitching
    union all
    (
        select distinct on (game_pk, batter_mlb_id) season, 'savant', batter_mlb_id::varchar
        from staging.savant_pitches
    )
    union all
    (
        select distinct on (game_pk, pitcher_mlb_id) season, 'savant', pitcher_mlb_id::varchar
        from staging.savant_pitches
    )
),
known_players as (
    select 'lahman' as source, lahman_player_id as source_player_id
    from analytics.dim_players
    where player_id is not null
    union all
    select 'retrosheet', player_id from analytics.dim_players where player_id is not null
    union all
    select 'mlb', player_id from analytics.dim_players where player_id is not null
    union all
    select 'fangraphs', fangraphs_id from analytics.dim_players where fangraphs_id is not null
    union all
    select 'savant', mlb_id::varchar from analytics.dim_players where mlb_id is not null
),
players as (
    select
        l.season,
        l.source,
        count(*) as stat_lines,
        count(distinct l.source_player_id) as players,
        count(distinct l.source_player_id) filter (where k.source_player_id is null)
            as unmatched_players
    from player_lines as l
    left join known_players as k
        on k.source = l.source and k.source_player_id = l.source_player_id
    group by l.season, l.source
),
games as (
    select
        season,
        'retrosheet' as source,
        count(*) as games,
        count(*) filter (where has_box_score is not true) as games_without_box_score,
        count(*) filter (where has_play_by_play is not true) as games_without_play_by_play,
        null as unmatched_games
    from staging.retrosheet_games
    group by season
    union all
    select
        season,
        'mlb',
        count(*),
        count(*) filter (where has_box_score is not true),
        count(*) filter (where has_play_by_play is not true),
        null
    from staging.mlb_games
    group by season
    union all
    select
        season,
        'savant',
        count(distinct game_pk),
        null,
        null,
        count(distinct game_pk) filter (where game_id is null)
    from staging.savant_pitches
    group by season
)
-- A full join, so games without a single player line still show up.
select
    season,
    source,
    coalesce(p.stat_lines, 0) as stat_lines,
    coalesce(p.players, 0) as players,
    coalesce(p.unmatched_players, 0) as unmatched_players,
    g.games,
    g.games_without_box_score,
    g.games_without_play_by_play,
    g.unmatched_games
from players as p
full join games as g using (season, source);
