-- analytics.fct_framing_game: the runs a catcher saved by framing, for one pitcher in one game.
-- Grain: one row per game, catcher and pitcher. Key: (game_id, catcher_id, pitcher_id).
-- Framing is getting called strikes on pitches that are usually called balls.
-- called_pitches are the pitches the batter took that the umpire called. extra_strikes are the
-- strikes called above the number expected from where they crossed the plate and the count.
-- framing_runs is the catcher's average for the whole season times these pitches, at 0.125 runs
-- a strike. The average is pulled toward zero by adding 1,500 average pitches, because a catcher
-- with few pitches is mostly luck. So it is the same help for every pitcher he caught, and it
-- adds up over any games. Pitcher WAR takes it away from the pitcher.
-- 1,500 was chosen because it matched FanGraphs' framing best in 2025. FanGraphs has its own
-- model, so the two only come close.
-- How the chance of a strike is found:
-- 1. Put each pitch in a cell: how far it is from the middle of the plate, in steps of 0.1 feet
--    toward or away from the batter, and how high it is, in steps of 1/20 of his strike zone.
-- 2. Take each cell's share of strikes, smoothed over the cells around it.
-- 3. Shift that for the count, because umpires call fewer strikes at 0-2 than at 3-0.
-- Pitches without a location, or in a plate appearance not matched to Retrosheet, are left out.
-- Source: Savant pitches, with the catcher from Retrosheet.
create or replace table analytics.fct_framing_game as
with matched as (
    -- play_number is on a plate appearance's last pitch, so carry it back to the earlier ones.
    select
        *,
        first_value(play_number ignore nulls) over (
            partition by game_id order by at_bat_number, pitch_number
            rows between current row and unbounded following
        ) as next_play_number
    from analytics.fct_pitches
),

called as (
    select
        m.season, m.game_id, m.pitcher_id, r.catcher_id, m.balls_before, m.strikes_before,
        (m.pitch_description = 'called_strike')::integer as is_strike,
        greatest(-20, least(20, round(
            10 * if(m.batter_side = 'L', -m.plate_x_feet, m.plate_x_feet)
        )))::integer as side_cell,
        greatest(-12, least(32, round(
            20 * (m.plate_z_feet - m.strike_zone_bottom_feet)
            / (m.strike_zone_top_feet - m.strike_zone_bottom_feet)
        )))::integer as height_cell
    from matched as m
    inner join staging.retrosheet_plays as r
        on r.game_id = m.game_id and r.play_number = m.next_play_number
    where m.pitch_description in ('called_strike', 'ball', 'blocked_ball')
        and m.plate_x_feet is not null and m.plate_z_feet is not null
        and m.strike_zone_top_feet > m.strike_zone_bottom_feet
        and r.catcher_id is not null and m.pitcher_id is not null
),

cells as (
    select season, side_cell, height_cell, count(*) as pitches, sum(is_strike) as strikes
    from called
    group by season, side_cell, height_cell
),

-- Nearby cells count too, with less weight the further away they are.
neighbors as (
    select
        x.step as side_step, y.step as height_step,
        exp(-(x.step * x.step + y.step * y.step) / 2.0) as weight
    from (select unnest(range(-3, 4))::integer as step) as x
    cross join (select unnest(range(-3, 4))::integer as step) as y
),

smoothed as (
    select
        c.season, c.side_cell, c.height_cell,
        greatest(0.0001, least(
            0.9999, sum(w.weight * n.strikes) / sum(w.weight * n.pitches)
        )) as chance
    from cells as c
    cross join neighbors as w
    inner join cells as n
        on n.season = c.season and n.side_cell = c.side_cell + w.side_step
        and n.height_cell = c.height_cell + w.height_step
    group by c.season, c.side_cell, c.height_cell
),

by_location as (
    select c.*, s.chance, ln(s.chance / (1 - s.chance)) as log_odds
    from called as c
    inner join smoothed as s
        on s.season = c.season and s.side_cell = c.side_cell and s.height_cell = c.height_cell
),

-- The shift in log odds that makes expected strikes equal called ones for each count. Two steps
-- of Newton's method, which guesses, checks how far off it is and corrects.
first_shifts as (
    select
        season, balls_before, strikes_before,
        sum(is_strike - chance) / sum(chance * (1 - chance)) as shift
    from by_location
    group by season, balls_before, strikes_before
),

first_pass as (
    select l.*, f.shift, 1 / (1 + exp(-(l.log_odds + f.shift))) as shifted_chance
    from by_location as l
    inner join first_shifts as f
        on f.season = l.season and f.balls_before = l.balls_before
        and f.strikes_before = l.strikes_before
),

shifts as (
    select
        season, balls_before, strikes_before,
        any_value(shift)
            + sum(is_strike - shifted_chance) / sum(shifted_chance * (1 - shifted_chance))
            as shift
    from first_pass
    group by season, balls_before, strikes_before
),

games as (
    select
        l.season, l.game_id, l.catcher_id, l.pitcher_id,
        count(*) as called_pitches,
        sum(l.is_strike - 1 / (1 + exp(-(l.log_odds + s.shift)))) as extra_strikes
    from by_location as l
    inner join shifts as s
        on s.season = l.season and s.balls_before = l.balls_before
        and s.strikes_before = l.strikes_before
    group by l.season, l.game_id, l.catcher_id, l.pitcher_id
)

select
    season, game_id, catcher_id, pitcher_id, called_pitches, extra_strikes,
    0.125 * called_pitches * sum(extra_strikes) over catcher_season
        / (sum(called_pitches) over catcher_season + 1500) as framing_runs
from games
window catcher_season as (partition by season, catcher_id);
