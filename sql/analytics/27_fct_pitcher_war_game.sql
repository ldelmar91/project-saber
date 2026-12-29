-- analytics.fct_pitcher_war_game: a pitcher's WAR (wins above replacement) for one game.
-- Grain: one row per pitcher in fct_pitching_game. Key: (game_id, team_id, player_id).
-- pitcher_war adds up over any games. It follows FanGraphs' method, so it is based on FIP and not
-- on runs allowed, but Saber calculates it: FanGraphs' own number is fwar, and only checks this.
-- How it works:
-- 1. FIP, with infield flies counted like strikeouts, on the scale of runs per nine innings.
--    Add the runs his catchers saved by framing, then divide by the park's FIP factor.
-- 2. Runs saved are the league's average (AL or NL) minus that. Divide by runs per win, which is
--    lower for a good pitcher who works deep, because his own games have fewer runs.
-- 3. Add the wins an average pitcher is worth over a replacement: 0.12 per nine innings for a
--    starter and 0.03 for a reliever.
-- 4. Multiply a reliever's by (1 + leverage_index) / 2, where leverage_index is the average when
--    he entered his games.
-- 5. Add the same small amount per inning for everyone, so a full season's pitchers total 430.
-- Steps 2 and 4 use his whole season with the team, starts and relief apart, so a date range
-- keeps his season's runs per win and leverage.
-- infield_flies are popups that landed within 130 feet of home plate, a distance chosen because
-- it matched FanGraphs' best in 2025. leverage_index is null for a start.
-- Has no rows for a season without FanGraphs' FIP park factors or Savant's pitches.
-- Source: Retrosheet, with Savant for infield flies and framing, and FanGraphs' park factors.
create or replace table analytics.fct_pitcher_war_game as
with popups as (
    select
        r.game_id, r.fielding_team_id as team_id, r.pitcher_id, count(*) as infield_flies
    from analytics.fct_pitches as p
    inner join analytics.fct_plays as r
        on r.game_id = p.game_id and r.play_number = p.play_number
    where p.pitch_result = 'in_play' and p.batted_ball_type = 'popup'
        -- Savant's hit coordinates: home plate is at (125.42, 198.27) and a unit is 2.5 feet.
        and 2.5 * sqrt((p.hit_coordinate_x - 125.42) ** 2 + (198.27 - p.hit_coordinate_y) ** 2)
            < 130
    group by r.game_id, r.fielding_team_id, r.pitcher_id
),

framing as (
    select game_id, pitcher_id, sum(framing_runs) as framing_runs
    from analytics.fct_framing_game
    group by game_id, pitcher_id
),

entries as (
    select
        p.game_id, p.pitcher_id,
        arg_min(l.leverage_index, p.play_number) as leverage_index
    from analytics.fct_plays as p
    inner join analytics.leverage_index as l
        on l.season = p.season and l.inning = least(p.inning, 10) and l.is_bottom = p.is_bottom
        and l.home_score_difference = greatest(-10, least(10, if(
            p.is_bottom,
            p.batting_team_score_before - p.fielding_team_score_before,
            p.fielding_team_score_before - p.batting_team_score_before
        )))
        and l.outs = p.outs_before and l.bases = p.bases_before
    group by p.game_id, p.pitcher_id
),

-- fip_points / innings is FIP before its constant.
lines as (
    select
        g.season, g.game_id, g.game_date, g.team_id, g.player_id, t.league,
        coalesce(g.games_started, 0) = 1 as is_start,
        g.outs_pitched, g.outs_pitched / 3 as innings, g.runs_allowed,
        coalesce(u.infield_flies, 0) as infield_flies,
        coalesce(f.framing_runs, 0) as framing_runs,
        if(coalesce(g.games_started, 0) = 1, null, e.leverage_index) as leverage_index,
        13 * g.home_runs_allowed + 3 * (g.walks_allowed + g.hit_batters)
            - 2 * (g.pitcher_strikeouts + coalesce(u.infield_flies, 0)) as fip_points,
        k.fip_park_factor
    from analytics.fct_pitching_game as g
    inner join analytics.park_factors as k
        on k.season = g.season and k.team_id = g.team_id and k.fip_park_factor is not null
    inner join analytics.dim_teams as t on t.season = g.season and t.team_id = g.team_id
    left join popups as u
        on u.game_id = g.game_id and u.team_id = g.team_id and u.pitcher_id = g.player_id
    left join framing as f on f.game_id = g.game_id and f.pitcher_id = g.player_id
    left join entries as e on e.game_id = g.game_id and e.pitcher_id = g.player_id
    where g.season in (select season from analytics.fct_framing_game)
),

-- Puts FIP on the scale of all runs allowed per nine innings, not just earned ones.
seasons as (
    select
        season,
        (9 * sum(runs_allowed) - sum(fip_points)) / nullif(sum(innings), 0) as fip_constant,
        count(distinct game_id) as games
    from lines
    group by season
),

leagues as (
    select
        l.season, l.league,
        sum(l.fip_points) / nullif(sum(l.innings), 0) + any_value(s.fip_constant)
            as runs_per_nine
    from lines as l
    inner join seasons as s on s.season = l.season
    group by l.season, l.league
),

-- run_points / innings is the pitcher's runs per nine innings, adjusted for framing and park.
adjusted as (
    select
        l.*, a.runs_per_nine as league_runs_per_nine,
        (l.fip_points + s.fip_constant * l.innings + 9 * l.framing_runs) / l.fip_park_factor
            as run_points
    from lines as l
    inner join seasons as s on s.season = l.season
    inner join leagues as a on a.season = l.season and a.league = l.league
),

roles as (
    select
        season, team_id, player_id, is_start,
        avg(innings) as innings_per_game,
        coalesce(
            sum(run_points) / nullif(sum(innings), 0), any_value(league_runs_per_nine)
        ) as runs_per_nine,
        any_value(league_runs_per_nine) as league_runs_per_nine,
        if(is_start, 1, (1 + coalesce(avg(leverage_index), 1)) / 2) as leverage_multiplier
    from adjusted
    group by season, team_id, player_id, is_start
),

wins as (
    select
        a.*,
        r.leverage_multiplier / 9 * (
            (a.league_runs_per_nine * a.innings - a.run_points) / (1.5 * (
                2 + (
                    (18 - r.innings_per_game) * r.league_runs_per_nine
                    + r.innings_per_game * r.runs_per_nine
                ) / 18
            ))
            + if(a.is_start, 0.12, 0.03) * a.innings
        ) as uncorrected_war
    from adjusted as a
    inner join roles as r
        on r.season = a.season and r.team_id = a.team_id and r.player_id = a.player_id
        and r.is_start = a.is_start
),

-- 430 wins for the 2,430 games of a full season.
corrections as (
    select
        w.season,
        (430 * any_value(s.games) / 2430 - sum(w.uncorrected_war)) / nullif(sum(w.innings), 0)
            as war_per_inning
    from wins as w
    inner join seasons as s on s.season = w.season
    group by w.season
)

select
    w.season, w.game_id, w.game_date, w.team_id, w.player_id, w.is_start, w.outs_pitched,
    w.infield_flies, w.framing_runs, w.leverage_index,
    w.uncorrected_war + c.war_per_inning * w.innings as pitcher_war
from wins as w
inner join corrections as c on c.season = w.season;
