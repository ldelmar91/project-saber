-- analytics.fct_fielding_runs_game: the runs a fielder saved at one position in one game.
-- Grain: one row per game, team, player and position. Key: (game_id, team_id, player_id, position).
-- position is 2 (catcher) to 9 (right field): Savant has no fielding runs for pitchers.
-- range_runs and arm_runs are for fielders, throwing_runs and blocking_runs for catchers, as
-- Savant gives them. fielding_runs adds them up, then subtracts the season's average at that
-- position for the same number of outs, so each position averages zero, as in FanGraphs' WAR.
-- A catcher's framing is not included: that is fct_framing_game.
-- Savant's rows are for a day, so a doubleheader is split by the outs played in each game.
-- game_date is the day a game started, as in fct_games. Savant puts all of a suspended game there
-- too, but Retrosheet dates each play by the day it happened.
-- The runs are null for a season without Savant's fielding.
-- Source: Savant for the runs, Retrosheet for who played where and for how long.
create or replace table analytics.fct_fielding_runs_game as
with fielders as (
    select
        p.season, p.game_id, g.game_date, p.fielding_team_id as team_id,
        p.outs_after - p.outs_before as outs,
        unnest([2, 3, 4, 5, 6, 7, 8, 9]) as position,
        unnest([
            catcher_id, first_baseman_id, second_baseman_id, third_baseman_id, shortstop_id,
            left_fielder_id, center_fielder_id, right_fielder_id
        ]) as player_id
    from staging.retrosheet_plays as p
    inner join staging.retrosheet_games as g on g.game_id = p.game_id
),

games as (
    select
        season, game_id, game_date, team_id, player_id, position, sum(outs) as outs_played
    from fielders
    where player_id is not null
    group by season, game_id, game_date, team_id, player_id, position
),

days as (
    select
        f.*, d.player_id,
        f.range_runs + f.arm_runs + f.throwing_runs + f.blocking_runs as saved_runs
    from staging.savant_fielding as f
    inner join analytics.dim_players as d on d.mlb_id = f.mlb_id
),

averages as (
    select season, position, sum(saved_runs) / sum(outs_played) as runs_per_out
    from days
    group by season, position
),

shares as (
    select
        *,
        -- A fielder can save runs without being there for an out, so split those evenly.
        coalesce(
            outs_played / nullif(sum(outs_played) over player_day, 0), 1 / count(*) over player_day
        ) as share
    from games
    window player_day as (partition by season, game_date, player_id, position)
)

select
    s.season, s.game_id, s.game_date, s.team_id, s.player_id, s.position, s.outs_played,
    s.share * d.range_runs as range_runs,
    s.share * d.arm_runs as arm_runs,
    s.share * d.throwing_runs as throwing_runs,
    s.share * d.blocking_runs as blocking_runs,
    coalesce(s.share * d.saved_runs, 0) - s.outs_played * a.runs_per_out as fielding_runs
from shares as s
left join averages as a on a.season = s.season and a.position = s.position
left join days as d
    on d.season = s.season and d.game_date = s.game_date and d.player_id = s.player_id
    and d.position = s.position;
