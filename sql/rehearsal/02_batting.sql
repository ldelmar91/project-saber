-- rehearsal.batting: one player's batting line in one game, from the MLB Stats API, under the
-- column names of analytics.fct_batting_game.
-- Grain: one row per player per team per game. Key: (game_id, team_id, player_id).
-- player_id is the Retrosheet ID, or 'mlb:' and the MLB ID for a player the register lacks.
create or replace table rehearsal.batting as
select
    g.game_id,
    g.game_date,
    g.completed_date,
    if(b.team_id = s.home_team_id, g.home_team_id, g.away_team_id) as team_id,
    coalesce(c.retrosheet_id, 'mlb:' || b.player_id) as player_id,
    b.plate_appearances,
    b.at_bats,
    b.runs,
    b.hits,
    b.doubles,
    b.triples,
    b.home_runs,
    b.rbi as runs_batted_in,
    b.stolen_bases,
    b.caught_stealing,
    b.base_on_balls as walks,
    b.intentional_walks,
    b.strike_outs as strikeouts,
    b.hit_by_pitch,
    b.sac_bunts as sacrifice_hits,
    b.sac_flies as sacrifice_flies,
    b.ground_into_double_play as grounded_into_double_plays,
    b.catchers_interference as reached_on_interference
from raw.boxscore_batting as b
inner join rehearsal.games as g on g.game_pk = b.game_pk
inner join raw.schedule_games as s on s.game_pk = b.game_pk
left join staging.chadwick_people as c on c.mlb_id = b.player_id;
