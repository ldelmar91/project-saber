-- staging.mlb_team_games: one team's record and totals in one game, from MLB box scores.
-- Grain: one row per team per game. Key: (game_id, team_id).
-- Columns are named as in staging.retrosheet_team_games. Batting and pitching add up the
-- players' lines, and errors are the box score's team total. Left on base is missing on purpose:
-- MLB's team figure adds up each batter's, so it is about twice the runners really left. The
-- other fielding totals, the manager and team earned runs aren't loaded.
create or replace table staging.mlb_team_games as
with batting as (
    select
        game_id, team_id,
        sum(plate_appearances)::integer as plate_appearances, sum(at_bats)::integer as at_bats,
        sum(runs)::integer as runs, sum(hits)::integer as hits, sum(doubles)::integer as doubles,
        sum(triples)::integer as triples, sum(home_runs)::integer as home_runs,
        sum(runs_batted_in)::integer as runs_batted_in,
        sum(stolen_bases)::integer as stolen_bases,
        sum(caught_stealing)::integer as caught_stealing, sum(walks)::integer as walks,
        sum(intentional_walks)::integer as intentional_walks,
        sum(strikeouts)::integer as strikeouts, sum(hit_by_pitch)::integer as hit_by_pitch,
        sum(sacrifice_hits)::integer as sacrifice_hits,
        sum(sacrifice_flies)::integer as sacrifice_flies,
        sum(grounded_into_double_plays)::integer as grounded_into_double_plays,
        sum(reached_on_interference)::integer as reached_on_interference
    from staging.mlb_batting
    group by game_id, team_id
),

pitching as (
    select
        game_id, team_id,
        sum(outs_pitched)::integer as outs_pitched, sum(batters_faced)::integer as batters_faced,
        sum(hits_allowed)::integer as hits_allowed,
        sum(doubles_allowed)::integer as doubles_allowed,
        sum(triples_allowed)::integer as triples_allowed,
        sum(runs_allowed)::integer as runs_allowed,
        sum(home_runs_allowed)::integer as home_runs_allowed,
        sum(walks_allowed)::integer as walks_allowed,
        sum(intentional_walks_allowed)::integer as intentional_walks_allowed,
        sum(pitcher_strikeouts)::integer as pitcher_strikeouts,
        sum(hit_batters)::integer as hit_batters, sum(wild_pitches)::integer as wild_pitches,
        sum(balks)::integer as balks,
        sum(sacrifice_hits_allowed)::integer as sacrifice_hits_allowed,
        sum(sacrifice_flies_allowed)::integer as sacrifice_flies_allowed,
        sum(stolen_bases_allowed)::integer as stolen_bases_allowed,
        sum(runners_caught_stealing)::integer as runners_caught_stealing
    from staging.mlb_pitching
    group by game_id, team_id
),

sides as (
    select
        season, game_id, game_pk, game_date, home_team_id as team_id,
        away_team_id as opponent_team_id, true as is_home,
        home_score as score, away_score as opponent_score
    from staging.mlb_games
    union all
    select
        season, game_id, game_pk, game_date, away_team_id, home_team_id, false,
        away_score, home_score
    from staging.mlb_games
)

select
    s.season,
    s.game_id,
    s.team_id,
    s.opponent_team_id,
    s.game_date,
    s.is_home,
    (s.score > s.opponent_score)::integer as wins,
    (s.score < s.opponent_score)::integer as losses,
    (s.score = s.opponent_score)::integer as ties,
    b.* exclude (game_id, team_id),
    p.* exclude (game_id, team_id),
    x.errors
from sides as s
left join batting as b on b.game_id = s.game_id and b.team_id = s.team_id
left join pitching as p on p.game_id = s.game_id and p.team_id = s.team_id
left join staging.mlb_season_teams as t on t.season = s.season and t.team_id = s.team_id
left join raw.boxscore_team as x on x.game_pk = s.game_pk and x.team_id = t.mlb_team_id;
