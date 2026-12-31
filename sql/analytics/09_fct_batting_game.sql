-- analytics.fct_batting_game: one player's batting line in one regular-season game.
-- Grain: one row per player per team per game. Key: (game_id, team_id, player_id).
-- Count games with count(distinct game_id): a traded player can have a line for both teams in
-- one suspended game. Includes players with no plate appearance, mostly pitchers, because games
-- played and some runs and steals depend on them.
-- Counts only: calculate rates such as AVG from summed counts. Source: Retrosheet.
-- A season Retrosheet hasn't published comes from the MLB Stats API instead, never both.
-- reached_with_no_out_made counts every time a batter reached without a hit, walk, hit by pitch
-- or interference and no out was made: errors, but also some fielder's choices and dropped third
-- strikes. For errors only, use fct_plays.batter_reached_on_error.
create or replace table analytics.fct_batting_game as
select
    season,
    game_id,
    team_id,
    player_id,
    opponent_team_id,
    game_date,
    is_home,
    lineup_position,
    played_designated_hitter,
    pinch_hit,
    pinch_ran,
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
    reached_with_no_out_made
from staging.retrosheet_batting
union all by name
select *
from staging.mlb_batting
where season not in (select season from staging.retrosheet_games);
