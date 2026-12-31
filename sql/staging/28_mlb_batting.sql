-- staging.mlb_batting: one player's batting line in one game, from MLB box scores.
-- Grain: one row per player per team per game. Key: (game_id, team_id, player_id).
-- Columns are named as in staging.retrosheet_batting. As there, a pitcher who never batted has a
-- line of zeros, so games played agree. Box scores have no pinch-hitter, pinch-runner or
-- designated-hitter flags, and no broad count of times reached with no out made.
-- lineup_position is the spot in the order: MLB's 301 is the first substitute in spot 3.
create or replace table staging.mlb_batting as
with lines as (
    select * exclude (completed_date, official_date, full_name, position, _loaded_at)
    from raw.boxscore_batting
    where games_played > 0
    union all by name
    select game_pk, team_id, player_id
    from raw.boxscore_pitching as p
    where games_played > 0
        and not exists (
            from raw.boxscore_batting as b
            where b.game_pk = p.game_pk and b.player_id = p.player_id and b.games_played > 0
        )
)

select
    g.season,
    g.game_id,
    t.team_id,
    l.player_id,
    if(t.team_id = g.home_team_id, g.away_team_id, g.home_team_id) as opponent_team_id,
    g.game_date,
    t.team_id = g.home_team_id as is_home,
    b.batting_order // 100 as lineup_position,
    coalesce(b.plate_appearances, 0) as plate_appearances,
    coalesce(b.at_bats, 0) as at_bats,
    coalesce(b.runs, 0) as runs,
    coalesce(b.hits, 0) as hits,
    coalesce(b.doubles, 0) as doubles,
    coalesce(b.triples, 0) as triples,
    coalesce(b.home_runs, 0) as home_runs,
    coalesce(b.rbi, 0) as runs_batted_in,
    coalesce(b.stolen_bases, 0) as stolen_bases,
    coalesce(b.caught_stealing, 0) as caught_stealing,
    coalesce(b.base_on_balls, 0) as walks,
    coalesce(b.intentional_walks, 0) as intentional_walks,
    coalesce(b.strike_outs, 0) as strikeouts,
    coalesce(b.hit_by_pitch, 0) as hit_by_pitch,
    coalesce(b.sac_bunts, 0) as sacrifice_hits,
    coalesce(b.sac_flies, 0) as sacrifice_flies,
    coalesce(b.ground_into_double_play, 0) as grounded_into_double_plays,
    coalesce(b.catchers_interference, 0) as reached_on_interference
from lines as b
inner join staging.mlb_games as g on g.game_pk = b.game_pk
left join staging.mlb_season_teams as t on t.season = g.season and t.mlb_team_id = b.team_id
left join staging.mlb_player_links as l on l.mlb_id = b.player_id;
