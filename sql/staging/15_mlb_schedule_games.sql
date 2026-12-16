-- staging.mlb_schedule_games: one finished regular-season game in the MLB schedule.
-- Grain: one row per game. Key: game_pk. Only for matching game IDs, never a source of stats.
-- Source: raw.mlb_schedule_games. Team IDs become Retrosheet codes, or null if not recognized.
create or replace table staging.mlb_schedule_games as
select
    g.season,
    g.game_pk,
    g.official_date as game_date,
    g.game_number,
    h.team_id as home_team_id,
    a.team_id as away_team_id,
    g.home_score,
    g.away_score
from raw.mlb_schedule_games as g
left join staging.mlb_teams as h on h.season = g.season and h.mlb_team_id = g.home_team_id
left join staging.mlb_teams as a on a.season = g.season and a.mlb_team_id = g.away_team_id;
