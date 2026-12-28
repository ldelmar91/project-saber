-- metrics.savant_season_line: xwOBA, average exit velocity and hard-hit rate for whole seasons.
-- Grain: one row per season and player, or per season, player and team when $by_team is true.
-- Params: $first_season, $last_season (inclusive); $role ('batter' for a batter's own contact,
-- 'pitcher' for what a pitcher allowed); $by_team. The team is the batting team for batters
-- and the fielding team for pitchers (decision 7).
-- Source: Baseball Savant (fct_pitches). Formulas, which match Savant's leaderboards:
--   xwoba                 = sum(expected_woba_value) / sum(expected_woba_denominator)
--   average_exit_velocity = avg(exit_velocity) over balls in play that aren't bunts
--   hard_hit_rate         = 100 * hard-hit balls / all balls in play, tracked or not
-- xwOBA three places, exit velocity one place (mph), hard-hit rate a percent to one place.
-- teams lists the player's teams in order of their first pitch for each.
with pitches as (
    select
        season, game_date, pitch_result, exit_velocity, is_bunt, is_hard_hit,
        expected_woba_value, expected_woba_denominator,
        if($role = 'batter', batter_id, pitcher_id) as player_id,
        if($role = 'batter', batting_team_id, fielding_team_id) as team_id
    from analytics.fct_pitches
    where season between $first_season and $last_season
),

stints as (
    select
        season, player_id, team_id,
        min(game_date) as first_pitch,
        count(*) as pitches,
        count(*) filter (where pitch_result = 'in_play') as balls_in_play,
        count(exit_velocity) filter (where not is_bunt) as measured_balls_in_play,
        sum(exit_velocity) filter (where not is_bunt) as exit_velocity_sum,
        sum(is_hard_hit) as hard_hit_balls,
        sum(expected_woba_value) as expected_woba_value,
        sum(expected_woba_denominator) as expected_woba_denominator
    from pitches
    group by season, player_id, team_id
),

players as (
    select
        s.season, s.player_id, if($by_team, s.team_id, null) as team_id,
        string_agg(coalesce(t.team_name, s.team_id), ', ' order by s.first_pitch) as teams,
        string_agg(coalesce(t.bbref_team_id, s.team_id), ', ' order by s.first_pitch) as team_codes,
        sum(s.pitches) as pitches, sum(s.balls_in_play) as balls_in_play,
        sum(s.measured_balls_in_play) as measured_balls_in_play,
        sum(s.exit_velocity_sum) as exit_velocity_sum,
        sum(s.hard_hit_balls) as hard_hit_balls,
        sum(s.expected_woba_value) as expected_woba_value,
        sum(s.expected_woba_denominator) as expected_woba_denominator
    from stints as s
    left join analytics.dim_teams as t on t.season = s.season and t.team_id = s.team_id
    group by s.season, s.player_id, if($by_team, s.team_id, null)
)

select
    r.season, r.player_id, p.player_name, r.team_id, r.teams, r.team_codes, $role as role,
    r.pitches, r.balls_in_play, r.measured_balls_in_play, r.hard_hit_balls,
    r.expected_woba_denominator,
    round(r.expected_woba_value / nullif(r.expected_woba_denominator, 0), 3) as xwoba,
    round(r.exit_velocity_sum / nullif(r.measured_balls_in_play, 0), 1) as average_exit_velocity,
    round(100 * r.hard_hit_balls / nullif(r.balls_in_play, 0), 1) as hard_hit_rate,
    'savant' as source
from players as r
left join analytics.dim_players as p on p.player_id = r.player_id
order by r.season, p.player_name, r.player_id, r.teams
