-- staging.mlb_pitching: one pitcher's line in one game, from MLB box scores.
-- Grain: one row per pitcher per team per game. Key: (game_id, team_id, player_id).
-- Columns are named as in staging.retrosheet_pitching. pitching_order isn't in the box score.
-- Leaves out a pitcher announced but never used: MLB lists him with no games played, and
-- Retrosheet doesn't list him. A pitcher who only faced no batter did play, so he stays.
create or replace table staging.mlb_pitching as
select
    g.season,
    g.game_id,
    t.team_id,
    l.player_id,
    if(t.team_id = g.home_team_id, g.away_team_id, g.home_team_id) as opponent_team_id,
    g.game_date,
    t.team_id = g.home_team_id as is_home,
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
inner join staging.mlb_games as g on g.game_pk = p.game_pk
left join staging.mlb_season_teams as t on t.season = g.season and t.mlb_team_id = p.team_id
left join staging.mlb_player_links as l on l.mlb_id = p.player_id
where p.games_played > 0;
