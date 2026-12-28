# Worked examples: question to SQL

Questions the Tier 1 tools can't answer, each with the SQL the agent should write and what its answer must say. They show the patterns in `schema.md` at work. For standings, leaderboards and season or date-range lines, use the Tier 1 tools instead. Changes need human approval (CLAUDE.md).

Status: **draft** for review (Dec 27, 2026).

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
**Question:** What is Cal Raleigh's OPS against left-handers compared with right-handers?

```sql
with latest as (select max(season) as season from analytics.season_sources),
by_hand as (
    select
        p.pitcher_hand,
        sum(p.plate_appearances) as plate_appearances,
        sum(p.at_bats) as at_bats,
        sum(p.hits) as hits,
        sum(p.walks) as walks,
        sum(p.hit_by_pitch) as hit_by_pitch,
        sum(p.sacrifice_flies) as sacrifice_flies,
        sum(p.singles) + 2 * sum(p.doubles) + 3 * sum(p.triples) + 4 * sum(p.home_runs)
            as total_bases
    from analytics.fct_plays as p
    join latest on p.season = latest.season
    where p.batter_id = 'ralec001'
    group by p.pitcher_hand
)
select
    pitcher_hand,
    plate_appearances,
    round(
        (hits + walks + hit_by_pitch) / nullif(at_bats + walks + hit_by_pitch + sacrifice_flies, 0)
        + total_bases / nullif(at_bats, 0),
        3
    ) as ops
from by_hand
order by pitcher_hand
```

**Say:** source Retrosheet play-by-play; OPS is OBP plus SLG, each from summed counts; PA on each side.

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
order by win_pct desc, wins desc
limit 10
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
order by f.avg_speed desc
limit 10
```

**Say:** source Statcast for speed, Lahman for games started (as `season_sources` names); the minimums (10 starts, 200 four-seamers) are assumptions with no official standard, so say them and offer to change them.

## 9. Value per playing time, from two sources
**Question:** Which hitters with at least 300 plate appearances had the most fWAR per 600 PA?

```sql
with latest as (select max(season) as season from analytics.season_sources),
pa as (
    select t.season, t.player_id, sum(t.plate_appearances) as plate_appearances
    from analytics.fct_batting_season_totals as t
    join latest on t.season = latest.season
    group by t.season, t.player_id
)
select
    pl.player_name,
    pa.plate_appearances,
    round(a.fwar, 1) as fwar,
    round(600.0 * a.fwar / pa.plate_appearances, 1) as fwar_per_600_pa
from pa
join analytics.fct_advanced_batting_season as a
    on a.season = pa.season and a.player_id = pa.player_id
join analytics.dim_players as pl on pl.player_id = pa.player_id
where pa.plate_appearances >= 300
order by fwar_per_600_pa desc
limit 10
```

**Say:** fWAR from FanGraphs (batting only), PA from Lahman; the 300 PA minimum is an assumption. FanGraphs rows combine a traded player's teams, so PA are summed by player before joining.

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
order by wins desc, losses
limit 10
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
