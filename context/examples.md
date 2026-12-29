# Worked examples: question to SQL

Questions the Tier 1 tools can't answer, each with the SQL the agent should write and what its answer must say. They show the patterns in `schema.md` at work. For standings, leaderboards and season or date-range lines, use the Tier 1 tools instead. Changes need human approval (CLAUDE.md).

Status: **approved** (Dec 28, 2026), after the owner's first hands-on use.

Each example is a single `select` against `analytics.*`. Player IDs come from the `find_player` tool first (Cal Raleigh is `ralec001`, Tarik Skubal `skubt001`); team IDs from `dim_teams` (Seattle is `SEA`). "This season" is `max(season)` in `season_sources`. A test runs every query here against the loaded database.

## 1. A batter with runners in scoring position
**Question:** How did Cal Raleigh hit with runners in scoring position this season?

```sql
with latest as (select max(season) as season from analytics.season_sources)
select
    sum(p.plate_appearances) as plate_appearances,
    sum(p.at_bats) as at_bats,
    sum(p.hits) as hits,
    sum(p.home_runs) as home_runs,
    sum(p.runs_batted_in) as runs_batted_in,
    round(sum(p.hits) / nullif(sum(p.at_bats), 0), 3) as batting_average,
    round(
        (sum(p.hits) + sum(p.walks) + sum(p.hit_by_pitch))
        / nullif(sum(p.at_bats) + sum(p.walks) + sum(p.hit_by_pitch) + sum(p.sacrifice_flies), 0),
        3
    ) as on_base_percentage,
    round(
        (sum(p.singles) + 2 * sum(p.doubles) + 3 * sum(p.triples) + 4 * sum(p.home_runs))
        / nullif(sum(p.at_bats), 0),
        3
    ) as slugging
from analytics.fct_plays as p
join latest on p.season = latest.season
where p.batter_id = 'ralec001'
  and p.has_runner_in_scoring_position
```

**Say:** source Retrosheet play-by-play; "scoring position" means a runner on second or third before the play; the sample size (PA).

## 2. A batter's split against left-handed pitchers
**Question:** How does Cal Raleigh hit left-handers compared with right-handers?

```sql
with latest as (select max(season) as season from analytics.season_sources),
by_hand as (
    select
        p.season,
        p.pitcher_hand,
        sum(p.plate_appearances) as plate_appearances,
        sum(p.at_bats) as at_bats,
        sum(p.hits) as hits,
        sum(p.singles) as singles,
        sum(p.doubles) as doubles,
        sum(p.triples) as triples,
        sum(p.home_runs) as home_runs,
        sum(p.walks) as walks,
        sum(p.walks) - sum(p.intentional_walks) as unintentional_walks,
        sum(p.hit_by_pitch) as hit_by_pitch,
        sum(p.sacrifice_flies) as sacrifice_flies
    from analytics.fct_plays as p
    join latest on p.season = latest.season
    where p.batter_id = 'ralec001'
    group by p.season, p.pitcher_hand
)
select
    h.pitcher_hand,
    h.plate_appearances,
    round(
        (h.hits + h.walks + h.hit_by_pitch)
            / nullif(h.at_bats + h.walks + h.hit_by_pitch + h.sacrifice_flies, 0)
        + (h.singles + 2 * h.doubles + 3 * h.triples + 4 * h.home_runs) / nullif(h.at_bats, 0),
        3
    ) as ops,
    round(
        (
            c.walk_weight * h.unintentional_walks + c.hit_by_pitch_weight * h.hit_by_pitch
            + c.single_weight * h.singles + c.double_weight * h.doubles
            + c.triple_weight * h.triples + c.home_run_weight * h.home_runs
        ) / nullif(h.at_bats + h.unintentional_walks + h.sacrifice_flies + h.hit_by_pitch, 0),
        3
    ) as woba
from by_hand as h
join analytics.season_constants as c on c.season = h.season
order by h.pitcher_hand
```

**Say:** source Retrosheet play-by-play; wOBA uses the season's FanGraphs weights, the same on both sides; PA on each side, because a split has no qualifying minimum. The same query works for home and road (`is_bottom` is true when the home team bats) or runners in scoring position. Example 13 shows wRC+, which works against left- or right-handers but never for home or road games alone.

## 3. A team's home and road records over dates
**Question:** What was Seattle's home and road record after the All-Star break (July 18 on)?

```sql
select
    case when g.is_home then 'home' else 'road' end as venue,
    sum(g.wins) as wins,
    sum(g.losses) as losses,
    round(sum(g.wins) / nullif(sum(g.wins) + sum(g.losses), 0), 3) as win_pct
from analytics.fct_team_game as g
where g.team_id = 'SEA'
  and g.season = (select max(season) from analytics.season_sources)
  and g.game_date >= date '2025-07-18'
group by venue
order by venue
```

**Say:** source Retrosheet; the dates used, and that the break's date was assumed from the question, not looked up.

## 4. Records in one-run games
**Question:** Which teams had the best records in one-run games this season?

```sql
with latest as (select max(season) as season from analytics.season_sources),
one_run as (
    select g.season, tg.team_id, tg.wins, tg.losses
    from analytics.fct_games as g
    join latest on g.season = latest.season
    join analytics.fct_team_game as tg on tg.game_id = g.game_id
    where abs(g.home_score - g.away_score) = 1
)
select
    t.team_name,
    t.bbref_team_id as team_code,
    sum(o.wins) as wins,
    sum(o.losses) as losses,
    round(sum(o.wins) / nullif(sum(o.wins) + sum(o.losses), 0), 3) as win_pct
from one_run as o
join analytics.dim_teams as t on t.season = o.season and t.team_id = o.team_id
group by t.team_name, t.bbref_team_id
qualify rank() over (order by win_pct desc) <= 10
order by win_pct desc, wins desc
```

**Say:** source Retrosheet; games joined on `game_id`, so doubleheaders count separately.

## 5. A team's ERA over dates
**Question:** What was Detroit's team ERA in August?

```sql
select
    sum(p.outs_pitched) as outs_pitched,
    sum(p.earned_runs) as earned_runs,
    round(27.0 * sum(p.earned_runs) / nullif(sum(p.outs_pitched), 0), 2) as era
from analytics.fct_pitching_game as p
where p.team_id = 'DET'
  and p.game_date between date '2025-08-01' and date '2025-08-31'
```

**Say:** source Retrosheet; team ERA sums the pitchers' earned runs (not the team's earned runs, which can be lower); innings as outs / 3.

## 6. Most home runs in a month
**Question:** Who hit the most home runs in July?

```sql
with july as (
    select b.season, b.player_id, sum(b.home_runs) as home_runs,
        sum(b.plate_appearances) as plate_appearances
    from analytics.fct_batting_game as b
    where b.game_date between date '2025-07-01' and date '2025-07-31'
    group by b.season, b.player_id
)
select
    rank() over (order by j.home_runs desc) as rank,
    pl.player_name,
    j.home_runs,
    j.plate_appearances
from july as j
join analytics.dim_players as pl on pl.player_id = j.player_id
qualify rank() over (order by j.home_runs desc) <= 5
order by rank, pl.player_name
```

**Say:** source Retrosheet; ties share a rank. (The `batting_leaders_by_dates` tool also answers this; use it when it fits.)

## 7. A pitcher's arsenal
**Question:** What does Tarik Skubal throw, and how hard?

```sql
with latest as (select max(season) as season from analytics.season_sources)
select
    p.pitch_name,
    count(*) as pitches,
    round(100.0 * count(*) / sum(count(*)) over (), 1) as usage_pct,
    round(avg(p.pitch_speed), 1) as avg_speed_mph,
    round(avg(p.spin_rate)) as avg_spin_rpm,
    sum(case when p.plate_appearance_result in ('strikeout', 'strikeout_double_play') then 1 else 0 end)
        as strikeouts
from analytics.fct_pitches as p
join latest on p.season = latest.season
where p.pitcher_id = 'skubt001'
group by p.pitch_name
order by pitches desc
```

**Say:** source Statcast, via Baseball Savant; strikeouts here are Savant's, credited to the pitcher who finished the plate appearance, so they can differ slightly from the official count.

## 8. The hardest throwers
**Question:** Which starters had the fastest average four-seam fastball this season?

```sql
with latest as (select max(season) as season from analytics.season_sources),
starters as (
    select t.player_id
    from analytics.fct_pitching_season_totals as t
    join latest on t.season = latest.season
    group by t.player_id
    having sum(t.games_started) >= 10
),
fastballs as (
    select p.pitcher_id, count(*) as pitches, avg(p.pitch_speed) as avg_speed
    from analytics.fct_pitches as p
    join latest on p.season = latest.season
    where p.pitch_type = 'FF'
    group by p.pitcher_id
    having count(*) >= 200
)
select pl.player_name, f.pitches, round(f.avg_speed, 1) as avg_speed_mph
from fastballs as f
join starters as s on s.player_id = f.pitcher_id
join analytics.dim_players as pl on pl.player_id = f.pitcher_id
qualify rank() over (order by avg_speed_mph desc) <= 10
order by avg_speed_mph desc
```

**Say:** source Statcast for speed, Lahman for games started (as `season_sources` names); the minimums (10 starts, 200 four-seamers) are assumptions with no official standard, so say them and offer to change them.

## 9. Value per playing time
**Question:** Which hitters with at least 300 plate appearances had the most WAR per 600 PA?

```sql
with latest as (select max(season) as season from analytics.season_sources),
totals as (
    select
        w.player_id, sum(w.plate_appearances) as plate_appearances, sum(w.batter_war) as batter_war
    from analytics.fct_batter_war_game as w
    join latest on w.season = latest.season
    group by w.player_id
)
select
    pl.player_name,
    t.plate_appearances,
    round(t.batter_war, 1) as batter_war,
    round(600.0 * t.batter_war / t.plate_appearances, 1) as war_per_600_pa
from totals as t
join analytics.dim_players as pl on pl.player_id = t.player_id
where t.plate_appearances >= 300
qualify rank() over (order by war_per_600_pa desc) <= 10
order by war_per_600_pa desc
```

**Say:** batting WAR, calculated from Retrosheet and Statcast; the 300 PA minimum is an assumption. Filter `game_date` or `team_id` for dates or a team.

## 10. Extra-inning records
**Question:** Which teams won the most extra-inning games?

```sql
with latest as (select max(season) as season from analytics.season_sources),
extra as (
    select p.game_id
    from analytics.fct_plays as p
    join latest on p.season = latest.season
    group by p.game_id
    having max(p.inning) > 9
)
select
    t.team_name,
    sum(tg.wins) as wins,
    sum(tg.losses) as losses
from extra as e
join analytics.fct_team_game as tg on tg.game_id = e.game_id
join analytics.dim_teams as t on t.season = tg.season and t.team_id = tg.team_id
group by t.team_name
qualify rank() over (order by sum(tg.wins) desc) <= 10
order by wins desc, losses
```

**Say:** source Retrosheet play-by-play; extra innings start with a runner on second (since 2020).

## 11. Is the data complete?
**Question:** Are any games or players missing from the data?

```sql
select season, source, stat_lines, players, unmatched_players, games,
    games_without_box_score, games_without_play_by_play, unmatched_games
from analytics.source_coverage
order by season, source
```

**Say:** what each source holds for each loaded season, and any non-zero gap in plain words.

## 12. Best stretch of N games
**Question:** Who had the best 10-game stretch by OPS, qualified over those games?

```sql
with latest as (select max(season) as season from analytics.season_sources),
games as (
    select
        b.player_id,
        b.game_date,
        g.game_number,
        b.plate_appearances,
        b.at_bats,
        b.hits,
        b.doubles,
        b.triples,
        b.home_runs,
        b.walks,
        b.hit_by_pitch,
        b.sacrifice_flies
    from analytics.fct_batting_game as b
    join analytics.fct_games as g on g.game_id = b.game_id
    join latest on b.season = latest.season
    where b.plate_appearances > 0
),
windows as (
    select
        player_id,
        game_date as first_date,
        last_value(game_date) over w as last_date,
        count(*) over w as games,
        sum(plate_appearances) over w as plate_appearances,
        sum(at_bats) over w as at_bats,
        sum(hits) over w as hits,
        sum(doubles) over w as doubles,
        sum(triples) over w as triples,
        sum(home_runs) over w as home_runs,
        sum(walks) over w as walks,
        sum(hit_by_pitch) over w as hit_by_pitch,
        sum(sacrifice_flies) over w as sacrifice_flies
    from games
    window w as (
        partition by player_id order by game_date, game_number
        rows between current row and 9 following
    )
),
rated as (
    select
        *,
        (hits + walks + hit_by_pitch)
            / nullif(at_bats + walks + hit_by_pitch + sacrifice_flies, 0)
        + (hits + doubles + 2 * triples + 3 * home_runs) / nullif(at_bats, 0) as ops
    from windows
    where games = 10 and plate_appearances >= 31
),
best as (
    select *, row_number() over (partition by player_id order by ops desc) as pick
    from rated
)
select pl.player_name, b.first_date, b.last_date, b.plate_appearances, b.home_runs,
    round(b.ops, 3) as ops
from best as b
join analytics.dim_players as pl on pl.player_id = b.player_id
where b.pick = 1
qualify rank() over (order by round(b.ops, 3) desc) <= 10
order by ops desc
```

**Say:** source Retrosheet; a stretch is 10 straight games in which the player batted, and "qualified" means 31 PA, the 3.1 per game rule applied to those 10 games. Each player's best stretch only, so one hot month doesn't fill the list. Give the first and last dates exactly as the result shows them. wOBA can be cut this way too, with the formula in example 2.

## 13. A slump by a good player
**Question:** Which generally good hitter had the worst slump?

Neither "generally good" nor "slump" is in the glossary, so pick readings, state them, and answer: a good hitter is a qualified batter with a wRC+ of 115 or more for the season, and a slump is his worst 15-game OPS. Offer one other reading (a lower wRC+ bar, or a longer stretch) in a single line.

```sql
with latest as (select max(season) as season from analytics.season_sources),
team_games as (
    select max(n) as games
    from (
        select count(*) as n
        from analytics.fct_team_game as tg
        join latest on tg.season = latest.season
        group by tg.team_id
    )
),
stints as (
    select
        p.season, p.batter_id as player_id, p.batting_team_id as team_id,
        sum(p.plate_appearances) as plate_appearances,
        sum(
            c.walk_weight * (p.walks - p.intentional_walks)
            + c.hit_by_pitch_weight * p.hit_by_pitch + c.single_weight * p.singles
            + c.double_weight * p.doubles + c.triple_weight * p.triples
            + c.home_run_weight * p.home_runs
        ) / nullif(sum(
            p.at_bats + p.walks - p.intentional_walks + p.sacrifice_flies + p.hit_by_pitch
        ), 0) as woba
    from analytics.fct_plays as p
    join latest on p.season = latest.season
    join analytics.season_constants as c on c.season = p.season
    group by p.season, p.batter_id, p.batting_team_id
),
good as (
    select
        s.player_id,
        sum(
            s.plate_appearances * 100 * (
                (s.woba - c.league_woba) / c.woba_scale
                + c.runs_per_plate_appearance * (2 - f.park_factor)
            ) / b.wrc_per_plate_appearance
        ) / sum(s.plate_appearances) as wrc_plus
    from stints as s
    join analytics.season_constants as c on c.season = s.season
    join analytics.dim_teams as t on t.season = s.season and t.team_id = s.team_id
    join analytics.park_factors as f on f.season = s.season and f.team_id = s.team_id
    join analytics.league_baselines as b on b.season = s.season and b.league = t.league
    group by s.player_id
    having wrc_plus >= 115
       and sum(s.plate_appearances) >= (select round(3.1 * games) from team_games)
),
games as (
    select b.player_id, b.game_date, g.game_number, b.plate_appearances, b.at_bats, b.hits,
        b.doubles, b.triples, b.home_runs, b.walks, b.hit_by_pitch, b.sacrifice_flies
    from analytics.fct_batting_game as b
    join analytics.fct_games as g on g.game_id = b.game_id
    join latest on b.season = latest.season
    join good on good.player_id = b.player_id
    where b.plate_appearances > 0
),
windows as (
    select
        player_id,
        game_date as first_date,
        last_value(game_date) over w as last_date,
        count(*) over w as games,
        sum(plate_appearances) over w as plate_appearances,
        sum(at_bats) over w as at_bats,
        sum(hits) over w as hits,
        sum(doubles) over w as doubles,
        sum(triples) over w as triples,
        sum(home_runs) over w as home_runs,
        sum(walks) over w as walks,
        sum(hit_by_pitch) over w as hit_by_pitch,
        sum(sacrifice_flies) over w as sacrifice_flies
    from games
    window w as (
        partition by player_id order by game_date, game_number
        rows between current row and 14 following
    )
),
rated as (
    select
        *,
        (hits + walks + hit_by_pitch)
            / nullif(at_bats + walks + hit_by_pitch + sacrifice_flies, 0)
        + (hits + doubles + 2 * triples + 3 * home_runs) / nullif(at_bats, 0) as ops
    from windows
    where games = 15
),
worst as (
    select *, row_number() over (partition by player_id order by ops) as pick
    from rated
)
select pl.player_name, round(good.wrc_plus) as wrc_plus, w.first_date, w.last_date, w.plate_appearances,
    round(w.ops, 3) as ops
from worst as w
join good on good.player_id = w.player_id
join analytics.dim_players as pl on pl.player_id = w.player_id
where w.pick = 1
qualify rank() over (order by round(w.ops, 3)) <= 10
order by ops
```

**Say:** wRC+ and the 15-game OPS from Retrosheet, wRC+ with FanGraphs' constants and park factors; both readings are your assumptions, in one line each, with the other reading offered once.

## 14. Swings and misses
**Question:** Whose slider gets the most swings and misses?

```sql
with latest as (select max(season) as season from analytics.season_sources),
sliders as (
    select
        p.pitcher_id,
        count(*) filter (where p.pitch_description in (
            'swinging_strike', 'swinging_strike_blocked', 'foul_tip', 'missed_bunt',
            'bunt_foul_tip', 'foul', 'foul_bunt', 'hit_into_play'
        )) as swings,
        count(*) filter (where p.pitch_description in (
            'swinging_strike', 'swinging_strike_blocked', 'foul_tip', 'missed_bunt',
            'bunt_foul_tip'
        )) as whiffs
    from analytics.fct_pitches as p
    join latest on p.season = latest.season
    where p.pitch_type = 'SL'
    group by p.pitcher_id
    having swings >= 100
)
select
    pl.player_name,
    s.swings,
    s.whiffs,
    round(100.0 * s.whiffs / s.swings, 1) as whiff_rate
from sliders as s
join analytics.dim_players as pl on pl.player_id = s.pitcher_id
qualify rank() over (order by whiff_rate desc) <= 10
order by whiff_rate desc, s.swings desc
```

**Say:** source Statcast, via Baseball Savant; whiffs divided by swings, with the swings shown; the 100-swing minimum is an assumption; sweepers are a separate pitch type (`ST`) and aren't counted.
