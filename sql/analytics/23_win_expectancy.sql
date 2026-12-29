-- analytics.win_expectancy: the home team's chance of winning from each situation in a game.
-- Grain: one row per season, home team, inning, half, score difference, outs and bases.
-- Key: (season, home_team_id, inning, is_bottom, home_score_difference, outs, bases).
-- An input for WPA, and it assumes two equal teams: it is not a prediction for a real game.
-- inning is 1 to 10, where 10 means any extra inning. home_score_difference is the home team's
-- score minus the visitors', from -10 to 10; look up a bigger lead as 10. bases is written as in
-- fct_plays.bases_before.
-- How it works:
-- 1. Count how many runs scored in the rest of the inning from each outs-and-bases situation.
--    Only innings 1 to 8 count, because a winning run cuts later innings short.
-- 2. Scale that for each home park. FanGraphs' park factor is already halved, so the full effect
--    is 2 * park_factor - 1. Each chance of k runs is multiplied by exp(tilt * k), then the
--    chances are made to add up to 1 again. The tilt comes from the mean and variance of runs in
--    a whole inning, which moves the mean by very nearly the park's effect.
-- 3. Work back from the end of the game, one half-inning at a time.
-- A tie after nine innings is worth exactly 0.5, because equal teams get equal turns. Extra
-- innings start with a runner on second from 2020 on.
-- Has no rows for a season without park factors.
-- Source: Retrosheet plays, with FanGraphs' park factors.
create or replace table analytics.win_expectancy as
with recursive rest_of_inning as (
    select
        season,
        outs_before as outs,
        bases_before as bases,
        sum(runs) over (
            partition by game_id, inning, is_bottom
            order by play_number
            rows between current row and unbounded following
        )::integer as runs
    from analytics.fct_plays
    where inning <= 8
),

run_chances as (
    select
        season, outs, bases, runs,
        count(*) / sum(count(*)) over (partition by season, outs, bases) as chance
    from rest_of_inning
    group by season, outs, bases, runs
),

whole_inning as (
    select
        season,
        sum(chance * runs) as mean_runs,
        sum(chance * runs * runs) - sum(chance * runs) ** 2 as variance
    from run_chances
    where outs = 0 and bases = '___'
    group by season
),

parks as (
    select
        p.season,
        p.team_id as home_team_id,
        coalesce(ln(2 * p.park_factor - 1) * w.mean_runs / nullif(w.variance, 0), 0) as tilt
    from analytics.park_factors as p
    inner join whole_inning as w on w.season = p.season
    where p.team_id is not null
),

park_run_chances as (
    select
        p.season, p.home_team_id, r.outs, r.bases, r.runs,
        r.chance * exp(p.tilt * r.runs) / sum(r.chance * exp(p.tilt * r.runs)) over (
            partition by p.season, p.home_team_id, r.outs, r.bases
        ) as chance
    from parks as p
    inner join run_chances as r on r.season = p.season
),

-- Wider than the finished table, so the cap at 10 doesn't affect the calculation.
differences as (
    select unnest(range(-30, 31))::integer as difference
),

-- The home team's chance at the start of each half-inning. half_inning counts from 1 (the top of
-- the first) to 18 (the bottom of the ninth); 19 is a game that has gone through nine innings.
half_starts as (
    select
        p.season, p.home_team_id, 19 as half_inning, d.difference,
        case when d.difference > 0 then 1.0 when d.difference = 0 then 0.5 else 0.0 end::double
            as home_win_expectancy
    from parks as p
    cross join differences as d
    union all
    select
        n.season, n.home_team_id, n.half_inning - 1, d.difference,
        sum(c.chance * n.home_win_expectancy)
    from (select distinct half_inning from half_starts) as h
    cross join differences as d
    inner join park_run_chances as c on c.outs = 0 and c.bases = '___'
    inner join half_starts as n
        on n.season = c.season and n.home_team_id = c.home_team_id
        and n.difference = greatest(-30, least(
            30, d.difference + if(h.half_inning % 2 = 1, c.runs, -c.runs)
        ))
    where h.half_inning > 1
    group by n.season, n.home_team_id, n.half_inning, d.difference
),

-- The bottom of an extra inning starts with a runner on second, so it has its own values.
extra_bottom_starts as (
    select
        n.season, n.home_team_id, d.difference,
        sum(c.chance * n.home_win_expectancy) as home_win_expectancy
    from differences as d
    inner join park_run_chances as c
        on c.outs = 0 and c.bases = if(c.season >= 2020, '_2_', '___')
    inner join half_starts as n
        on n.season = c.season and n.home_team_id = c.home_team_id and n.half_inning = 19
        and n.difference = greatest(-30, least(30, d.difference + c.runs))
    group by n.season, n.home_team_id, d.difference
),

-- What each half-inning leads to: the home team's chance once it is over, by score.
half_ends as (
    select
        season, home_team_id,
        half_inning // 2 as inning,
        half_inning % 2 = 1 as is_bottom,
        difference, home_win_expectancy
    from half_starts
    where half_inning > 1
    union all
    select season, home_team_id, 10, true, difference, home_win_expectancy
    from half_starts
    where half_inning = 19
    union all
    select season, home_team_id, 10, false, difference, home_win_expectancy
    from extra_bottom_starts
)

select
    e.season,
    e.home_team_id,
    e.inning::integer as inning,
    e.is_bottom,
    d.difference as home_score_difference,
    c.outs,
    c.bases,
    sum(c.chance * e.home_win_expectancy) as home_win_expectancy
from (select distinct season, home_team_id, inning, is_bottom from half_ends) as h
cross join differences as d
inner join park_run_chances as c on c.season = h.season and c.home_team_id = h.home_team_id
inner join half_ends as e
    on e.season = h.season and e.home_team_id = h.home_team_id
    and e.inning = h.inning and e.is_bottom = h.is_bottom
    and e.difference = greatest(-30, least(
        30, d.difference + if(h.is_bottom, c.runs, -c.runs)
    ))
where d.difference between -10 and 10
group by e.season, e.home_team_id, e.inning, e.is_bottom, d.difference, c.outs, c.bases;
