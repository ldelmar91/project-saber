-- analytics.fct_runner_advances: what a runner did on a hit or fly ball, in runs above average.
-- Grain: one row per play and runner. Key: (game_id, play_number, runner_id).
-- Covers runners already on base for singles, doubles and fly outs to the outfield with fewer
-- than two out. Steals and other plays are not here.
-- result is scored, out, or the base he reached. Runners whose result Retrosheet doesn't show,
-- such as when another runner's out ended the inning, are left out.
-- advance_runs compares the value of that result with the average for runners in the same spot:
-- same kind of play, base, outs, fielder and distance. The value is what a lone runner there is
-- worth, from how many runs scored in the rest of the inning.
-- It is then multiplied by 0.73, chosen because it matched Savant's extra-base running best in
-- 2025. It is only an estimate: Savant also knows how fast the runner is and how far he had to go.
-- Source: Retrosheet plays, with hit distance from Savant.
create or replace table analytics.fct_runner_advances as
with rest_of_inning as (
    select
        season, outs_before as outs, bases_before as bases,
        sum(runs) over (
            partition by game_id, inning, is_bottom order by play_number
            rows between current row and unbounded following
        ) as runs
    from analytics.fct_plays
    where inning <= 8  -- a winning run cuts the ninth short
),

run_expectancy as (
    select season, outs, bases, avg(runs) as runs
    from rest_of_inning
    where bases in ('___', '1__', '_2_', '__3')
    group by season, outs, bases
),

distances as (
    select game_id, play_number, any_value(hit_distance_feet) as hit_distance_feet
    from analytics.fct_pitches
    where play_number is not null and pitch_result = 'in_play'
    group by game_id, play_number
),

plays as (
    select
        p.*,
        case when p.singles = 1 then 'single' when p.doubles = 1 then 'double' else 'fly_out' end
            as play_type,
        p.outs_before + if(p.hits = 1, 0, 1) as outs_when_running,
        -- Seven groups by distance, and one for unknown.
        case
            when d.hit_distance_feet is null then 0
            else 1 + (d.hit_distance_feet > 150)::integer + (d.hit_distance_feet > 220)::integer
                + (d.hit_distance_feet > 260)::integer + (d.hit_distance_feet > 290)::integer
                + (d.hit_distance_feet > 320)::integer + (d.hit_distance_feet > 350)::integer
        end as distance_group
    from staging.retrosheet_plays as p
    left join distances as d on d.game_id = p.game_id and d.play_number = p.play_number
    where p.singles = 1 or p.doubles = 1
        or (
            p.plate_appearances = 1 and p.hits = 0 and p.outs_before < 2
            and p.batted_ball_type in ('fly_ball', 'line_drive')
            and p.first_fielder in (7, 8, 9)
            and p.outs_after > p.outs_before and p.batter_reached_on_error = 0
        )
),

runners as (
    select *, runner_on_first_id as runner_id, 1 as start_base, first_result as result from plays
    union all
    select *, runner_on_second_id, 2, second_result from plays
    union all
    select *, runner_on_third_id, 3, third_result from plays
),

valued as (
    select
        r.season, r.game_id, r.play_number, r.game_date,
        r.batting_team_id as team_id, r.runner_id, r.play_type, r.start_base, r.result,
        r.outs_before, r.first_fielder, r.distance_group,
        case r.result
            when 'scored' then 1
            when 'out' then coalesce(after_out.runs, 0) - empty.runs
            else reached.runs - empty.runs
        end as result_runs
    from runners as r
    inner join run_expectancy as empty
        on empty.season = r.season and empty.outs = r.outs_when_running and empty.bases = '___'
    left join run_expectancy as after_out
        on after_out.season = r.season and after_out.outs = r.outs_when_running + 1
        and after_out.bases = '___'
    left join run_expectancy as reached
        on reached.season = r.season and reached.outs = r.outs_when_running
        and reached.bases = case r.result
            when 'first' then '1__' when 'second' then '_2_' when 'third' then '__3'
        end
    where r.runner_id is not null and r.result is not null
)

select
    season, game_id, play_number, game_date, team_id, runner_id, play_type, start_base, result,
    0.73 * (
        result_runs - avg(result_runs) over (
            partition by
                season, play_type, start_base, outs_before, first_fielder, distance_group
        )
    ) as advance_runs
from valued;
