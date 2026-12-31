-- analytics.fct_team_game: one team's record and totals in one regular-season game.
-- Grain: one row per team per game, so two rows per game. Key: (game_id, team_id).
-- wins, losses and ties are 1 or 0: add them up for a record over any dates.
-- team_earned_runs can be lower than the sum of the team's pitchers, so it doesn't match
-- fct_team_season.pitcher_earned_runs (design doc section 5). For a team ERA, add up
-- earned_runs in fct_pitching_game. Counts only. Source: Retrosheet.
-- A season Retrosheet hasn't published comes from the MLB Stats API instead, never both.
-- reached_with_no_out_made counts every time a batter reached without a hit, walk, hit by pitch
-- or interference and no out was made: errors, but also some fielder's choices and dropped third
-- strikes. For errors only, use fct_plays.batter_reached_on_error.
create or replace table analytics.fct_team_game as
select
    season,
    game_id,
    team_id,
    opponent_team_id,
    game_date,
    is_home,
    manager_id,
    wins,
    losses,
    ties,
    plate_appearances,
    at_bats,
    runs,
    hits,
    doubles,
    triples,
    home_runs,
    runs_batted_in,
    stolen_bases,
    caught_stealing,
    walks,
    intentional_walks,
    strikeouts,
    hit_by_pitch,
    sacrifice_hits,
    sacrifice_flies,
    grounded_into_double_plays,
    reached_on_interference,
    reached_with_no_out_made,
    left_on_base,
    outs_pitched,
    batters_faced,
    hits_allowed,
    doubles_allowed,
    triples_allowed,
    runs_allowed,
    team_earned_runs,
    home_runs_allowed,
    walks_allowed,
    intentional_walks_allowed,
    pitcher_strikeouts,
    hit_batters,
    wild_pitches,
    balks,
    sacrifice_hits_allowed,
    sacrifice_flies_allowed,
    stolen_bases_allowed,
    runners_caught_stealing,
    putouts,
    assists,
    errors,
    double_plays,
    triple_plays,
    passed_balls
from staging.retrosheet_team_games
union all by name
select *
from staging.mlb_team_games
where season not in (select season from staging.retrosheet_games);
