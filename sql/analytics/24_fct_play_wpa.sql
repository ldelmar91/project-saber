-- analytics.fct_play_wpa: how much each play changed the batting team's chance of winning.
-- Grain: one row per play of fct_plays. Key: (game_id, play_number).
-- WPA (win probability added) can be added up over any plays: by credited_player_id for batters
-- and runners, or by pitcher_id with the sign reversed. In each game the winners' plays add up
-- to 0.5 and the losers' to -0.5, counting both batting and pitching.
-- credited_player_id is the batter on a plate appearance. On other plays it is the runner: the
-- one who stole, was caught or was picked off (the one furthest along if there were several), or
-- the runner furthest along on a wild pitch, passed ball or balk. fct_plays.batter_id would
-- credit those to whoever was at bat.
-- A play's effect is the chance before the next play minus the chance before this one; the last
-- play goes to 1 or 0 (0.5 for a tied game). Chances come from win_expectancy.
-- Null for a season without park factors.
-- Source: Retrosheet plays, with FanGraphs' park factors.
create or replace table analytics.fct_play_wpa as
with situations as (
    select
        *,
        if(is_bottom, batting_team_id, fielding_team_id) as home_team_id,
        if(
            is_bottom,
            batting_team_score_before - fielding_team_score_before,
            fielding_team_score_before - batting_team_score_before
        ) as home_score_difference
    from analytics.fct_plays
),

chances as (
    select
        s.*,
        w.home_win_expectancy as home_win_expectancy_before,
        case sign(s.home_score_difference + if(s.is_bottom, s.runs, -s.runs))
            when 1 then 1.0 when 0 then 0.5 when -1 then 0.0
        end::double as result_if_last
    from situations as s
    left join analytics.win_expectancy as w
        on w.season = s.season and w.home_team_id = s.home_team_id
        and w.inning = least(s.inning, 10) and w.is_bottom = s.is_bottom
        and w.home_score_difference = greatest(-10, least(10, s.home_score_difference))
        and w.outs = s.outs_before and w.bases = s.bases_before
),

changes as (
    select
        *,
        lead(home_win_expectancy_before, 1, result_if_last) over (
            partition by game_id order by play_number
        ) as home_win_expectancy_after
    from chances
)

select
    c.season,
    c.game_id,
    c.play_number,
    c.game_date,
    c.batting_team_id,
    c.fielding_team_id,
    if(c.plate_appearances = 1, c.batter_id, coalesce(p.acting_runner_id, c.batter_id))
        as credited_player_id,
    c.pitcher_id,
    c.home_win_expectancy_before,
    c.home_win_expectancy_after,
    (c.home_win_expectancy_after - c.home_win_expectancy_before) * if(c.is_bottom, 1, -1)
        as win_probability_added
from changes as c
inner join staging.retrosheet_plays as p
    on p.game_id = c.game_id and p.play_number = c.play_number;
