-- analytics.leverage_index: how much is riding on a plate appearance in each situation.
-- Grain: one row per season, inning, half, score difference, outs and bases.
-- Key: (season, inning, is_bottom, home_score_difference, outs, bases). The columns mean the same
-- as in win_expectancy, whose inning 10 is any extra inning and whose leads stop at 10.
-- 1 is an average plate appearance of the season; 2 matters twice as much.
-- It is the average size of the change in win expectancy, over everything that happened in the
-- season's plate appearances with those outs and bases, divided by the league's average. It is
-- for average parks, so it uses win_expectancy's average over the 30 home teams.
-- An input for pitcher WAR. Has no rows for a season without park factors.
-- Source: Retrosheet plays, with win_expectancy.
create or replace table analytics.leverage_index as
with results as (
    -- The ninth is left out because a winning run cuts it short.
    select
        season, outs_before as outs, bases_before as bases, outs_after, bases_after, runs,
        count(*) / sum(count(*)) over (partition by season, outs_before, bases_before) as chance
    from analytics.fct_plays
    where inning <= 8 and plate_appearances = 1
    group by season, outs_before, bases_before, outs_after, bases_after, runs
),

situations as (
    select
        season, inning, is_bottom, home_score_difference, outs, bases,
        avg(home_win_expectancy) as home_win_expectancy
    from analytics.win_expectancy
    group by season, inning, is_bottom, home_score_difference, outs, bases
),

outcomes as (
    select
        s.*, r.chance, r.outs_after, r.bases_after,
        s.home_score_difference + if(s.is_bottom, r.runs, -r.runs) as difference_after
    from situations as s
    inner join results as r
        on r.season = s.season and r.outs = s.outs and r.bases = s.bases
    -- The home team never bats in the last inning with a lead.
    where not (s.inning >= 9 and s.is_bottom and s.home_score_difference > 0)
),

-- result is filled in when the play ends the game. Otherwise next_* is the situation it leads to.
next_situations as (
    select
        *,
        case
            when inning >= 9 and is_bottom and difference_after > 0 then 1.0
            when inning >= 9 and is_bottom and outs_after = 3 and difference_after < 0 then 0.0
            when inning >= 9 and not is_bottom and outs_after = 3 and difference_after > 0 then 1.0
        end::double as result,
        if(outs_after = 3 and is_bottom, least(inning + 1, 10), inning) as next_inning,
        if(outs_after = 3, not is_bottom, is_bottom) as next_is_bottom,
        if(outs_after = 3, 0, outs_after) as next_outs
    from outcomes
),

swings as (
    select
        n.season, n.inning, n.is_bottom, n.home_score_difference, n.outs, n.bases,
        sum(n.chance * abs(coalesce(n.result, s.home_win_expectancy) - n.home_win_expectancy))
            as swing
    from next_situations as n
    left join situations as s
        on s.season = n.season and s.inning = n.next_inning and s.is_bottom = n.next_is_bottom
        and s.home_score_difference = greatest(-10, least(10, n.difference_after))
        and s.outs = n.next_outs
        and s.bases = case
            when n.outs_after < 3 then n.bases_after
            -- Extra innings start with a runner on second from 2020 on.
            when n.next_inning = 10 and n.season >= 2020 then '_2_'
            else '___'
        end
    group by n.season, n.inning, n.is_bottom, n.home_score_difference, n.outs, n.bases
),

averages as (
    select p.season, avg(s.swing) as average_swing
    from analytics.fct_plays as p
    inner join swings as s
        on s.season = p.season and s.inning = least(p.inning, 10) and s.is_bottom = p.is_bottom
        and s.home_score_difference = greatest(-10, least(10, if(
            p.is_bottom,
            p.batting_team_score_before - p.fielding_team_score_before,
            p.fielding_team_score_before - p.batting_team_score_before
        )))
        and s.outs = p.outs_before and s.bases = p.bases_before
    where p.plate_appearances = 1
    group by p.season
)

select
    s.season, s.inning, s.is_bottom, s.home_score_difference, s.outs, s.bases,
    s.swing / nullif(a.average_swing, 0) as leverage_index
from swings as s
inner join averages as a on a.season = s.season;
