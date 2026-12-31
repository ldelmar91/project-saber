-- rehearsal.pitching: one pitcher's line in one game, from the MLB Stats API, under the column
-- names of analytics.fct_pitching_game.
-- Grain: one row per pitcher per team per game. Key: (game_id, team_id, player_id).
-- player_id is the Retrosheet ID, or 'mlb:' and the MLB ID for a player the register lacks.
create or replace table rehearsal.pitching as
select
    g.game_id,
    g.game_date,
    g.completed_date,
    if(p.team_id = s.home_team_id, g.home_team_id, g.away_team_id) as team_id,
    coalesce(c.retrosheet_id, 'mlb:' || p.player_id) as player_id,
    p.games_started,
    p.games_finished,
    p.complete_games,
    p.wins,
    p.losses,
    p.saves,
    p.outs as outs_pitched,
    p.batters_faced,
    p.hits as hits_allowed,
    p.doubles as doubles_allowed,
    p.triples as triples_allowed,
    p.runs as runs_allowed,
    p.earned_runs,
    p.home_runs as home_runs_allowed,
    p.base_on_balls as walks_allowed,
    p.intentional_walks as intentional_walks_allowed,
    p.strike_outs as pitcher_strikeouts,
    p.hit_batsmen as hit_batters,
    p.wild_pitches,
    p.balks,
    p.sac_bunts as sacrifice_hits_allowed,
    p.sac_flies as sacrifice_flies_allowed,
    p.stolen_bases as stolen_bases_allowed,
    p.caught_stealing as runners_caught_stealing
from raw.boxscore_pitching as p
inner join rehearsal.games as g on g.game_pk = p.game_pk
inner join raw.schedule_games as s on s.game_pk = p.game_pk
left join staging.chadwick_people as c on c.mlb_id = p.player_id;
