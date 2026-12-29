-- analytics.fct_batter_war_game: a position player's WAR (wins above replacement) for one game.
-- Grain: one row per player in fct_batting_game. Key: (game_id, team_id, player_id).
-- batter_war is the sum of the eight *_runs columns divided by runs_per_win, and adds up over any
-- games. It follows FanGraphs' method, but Saber calculates it: FanGraphs' own only checks this.
-- batting_runs     runs created above the league average, adjusted for park and league.
-- steal_runs       steals and times caught, against the average for his times on first.
-- advance_runs     extra bases taken on hits and fly balls: fct_runner_advances, plus an equal
--                  amount per game that brings the season to Savant's total. Savant has no
--                  dates for it, so a season is Savant's number and a date range is close to it.
-- position_runs    credit for playing a hard position, by innings; a designated hitter's is by
--                  plate appearances, at 4.2 to a game.
-- fielding_runs    range and arm, or a catcher's throwing and blocking, from
--                  fct_fielding_runs_game.
-- framing_runs     strikes a catcher won by framing, from fct_framing_game.
-- league_runs      the same per plate appearance for a whole league, so each league's players
--                  average zero before replacement_runs.
-- replacement_runs what an average player is worth over a replacement, by plate appearances. A
--                  full season's players total 570 wins.
-- A pitcher gets no position_runs for pitching: that is in pitcher WAR.
-- Has no rows for a season without FanGraphs' constants and park factors or Savant's fielding.
-- Source: Retrosheet and Savant, with FanGraphs' constants and park factors.
create or replace table analytics.fct_batter_war_game as
with batting as (
    select
        p.game_id, p.batting_team_id as team_id, p.batter_id as player_id,
        any_value(p.season) as season,
        sum(p.plate_appearances) as plate_appearances,
        sum(p.plate_appearances) filter (where p.batter_position = 10) as hitter_appearances,
        sum(
            c.walk_weight * (p.walks - p.intentional_walks)
            + c.hit_by_pitch_weight * p.hit_by_pitch + c.single_weight * p.singles
            + c.double_weight * p.doubles + c.triple_weight * p.triples
            + c.home_run_weight * p.home_runs
        ) as woba_points,
        sum(p.at_bats + p.walks - p.intentional_walks + p.sacrifice_flies + p.hit_by_pitch)
            as woba_denominator,
        sum(p.singles + p.walks - p.intentional_walks + p.hit_by_pitch) as times_on_first
    from staging.retrosheet_plays as p
    inner join analytics.season_constants as c on c.season = p.season
    group by p.game_id, p.batting_team_id, p.batter_id
),

-- position_runs credit runs per 1,458 innings (162 games) at the position.
fielding as (
    select
        game_id, team_id, player_id,
        sum(outs_played * case position
            when 2 then 12.5
            when 3 then -12.5
            when 6 then 7.5
            when 7 then -7.5
            when 9 then -7.5
            else 2.5  -- second, third and center
        end) / (3 * 1458) as position_runs,
        sum(fielding_runs) as fielding_runs
    from analytics.fct_fielding_runs_game
    group by game_id, team_id, player_id
),

framing as (
    select game_id, catcher_id as player_id, sum(framing_runs) as framing_runs
    from analytics.fct_framing_game
    group by game_id, catcher_id
),

savant_advances as (
    select b.season, d.player_id, b.extra_base_runs
    from staging.savant_baserunning as b
    inner join analytics.dim_players as d on d.mlb_id = b.mlb_id
),

advances as (
    select game_id, team_id, runner_id as player_id, sum(advance_runs) as advance_runs
    from analytics.fct_runner_advances
    group by game_id, team_id, runner_id
),

lines as (
    select
        g.season, g.game_id, g.game_date, g.team_id, g.player_id, t.league,
        coalesce(b.plate_appearances, 0) as plate_appearances,
        coalesce(b.woba_points, 0) as woba_points,
        coalesce(b.woba_denominator, 0) as woba_denominator,
        coalesce(b.times_on_first, 0) as times_on_first,
        coalesce(g.stolen_bases, 0) * c.stolen_base_runs
            + coalesce(g.caught_stealing, 0) * c.caught_stealing_runs as raw_steal_runs,
        coalesce(a.advance_runs, 0) + (
            coalesce(v.extra_base_runs, 0) - sum(coalesce(a.advance_runs, 0)) over player_games
        ) / count(*) over player_games as advance_runs,
        coalesce(f.position_runs, 0)
            - 17.5 * coalesce(b.hitter_appearances, 0) / (162 * 4.2) as position_runs,
        coalesce(f.fielding_runs, 0) as fielding_runs,
        coalesce(m.framing_runs, 0) as framing_runs,
        k.park_factor, l.wrc_per_plate_appearance, c.league_woba, c.woba_scale,
        c.runs_per_plate_appearance, c.runs_per_win
    from analytics.fct_batting_game as g
    inner join analytics.season_constants as c
        on c.season = g.season and c.runs_per_win is not null
    inner join analytics.dim_teams as t on t.season = g.season and t.team_id = g.team_id
    inner join analytics.park_factors as k on k.season = g.season and k.team_id = g.team_id
    inner join analytics.league_baselines as l on l.season = g.season and l.league = t.league
    left join batting as b
        on b.game_id = g.game_id and b.team_id = g.team_id and b.player_id = g.player_id
    left join fielding as f
        on f.game_id = g.game_id and f.team_id = g.team_id and f.player_id = g.player_id
    left join advances as a
        on a.game_id = g.game_id and a.team_id = g.team_id and a.player_id = g.player_id
    left join framing as m on m.game_id = g.game_id and m.player_id = g.player_id
    left join savant_advances as v on v.season = g.season and v.player_id = g.player_id
    where g.season in (select season from staging.savant_fielding)
    window player_games as (partition by g.season, g.player_id)
),

runs as (
    select
        *,
        -- FanGraphs multiplies wOBA by all plate appearances, including the few wOBA leaves out,
        -- so spread those over the player's games with the team.
        (woba_points - league_woba * woba_denominator) / woba_scale * coalesce(
            sum(plate_appearances) over player_season
                / nullif(sum(woba_denominator) over player_season, 0),
            0
        )
        + plate_appearances * (
            runs_per_plate_appearance * (2 - park_factor) - wrc_per_plate_appearance
        ) as batting_runs,
        raw_steal_runs - times_on_first * (
            sum(raw_steal_runs) over whole_season
            / nullif(sum(times_on_first) over whole_season, 0)
        ) as steal_runs
    from lines
    window
        player_season as (partition by season, team_id, player_id),
        whole_season as (partition by season)
),

totals as (
    select
        *,
        -plate_appearances * sum(
            batting_runs + steal_runs + advance_runs + position_runs + fielding_runs
            + framing_runs
        ) over (partition by season, league)
            / nullif(sum(plate_appearances) over (partition by season, league), 0) as league_runs,
        -- 570 wins for the 2,430 games of a full season.
        plate_appearances * runs_per_win * 570
            * (count(distinct game_id) over (partition by season)) / 2430
            / nullif(sum(plate_appearances) over (partition by season), 0) as replacement_runs
    from runs
)

select
    season, game_id, game_date, team_id, player_id, plate_appearances,
    batting_runs, steal_runs, advance_runs, position_runs, fielding_runs, framing_runs,
    league_runs, replacement_runs,
    (
        batting_runs + steal_runs + advance_runs + position_runs + fielding_runs + framing_runs
        + league_runs + replacement_runs
    ) / runs_per_win as batter_war
from totals;
