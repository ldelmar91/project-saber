-- analytics.fct_team_season_totals: each team's season totals, from whichever source
-- analytics.season_sources names for the season (context/metrics.md, decision 1). Season
-- metrics and the agent read this table, so they never choose a source.
-- Grain: one row per season and team. Key: (season, team_id).
-- Holds only the stats check 2 shows both sources agree on. Saves, complete games and
-- pitcher_earned_runs are the pitchers' sums in both sources; Retrosheet's own team earned runs
-- measure something else (design doc section 5) and are not used here.
create or replace table analytics.fct_team_season_totals as
with lahman as (
    select
        f.season, f.team_id, 'lahman' as source,
        f.games, f.wins, f.losses, f.runs, f.at_bats, f.hits, f.doubles, f.triples, f.home_runs,
        f.walks, f.strikeouts, f.stolen_bases, f.caught_stealing, f.hit_by_pitch,
        f.sacrifice_flies, f.complete_games, f.saves, f.outs_pitched, f.hits_allowed,
        f.runs_allowed, f.pitcher_earned_runs, f.home_runs_allowed, f.walks_allowed,
        f.pitcher_strikeouts, f.errors, f.double_plays
    from analytics.fct_team_season as f
    inner join analytics.season_sources as s
        on s.season = f.season and s.season_totals_source = 'lahman'
),

pitchers as (
    select
        season, team_id,
        sum(complete_games) as complete_games, sum(saves) as saves,
        sum(earned_runs) as pitcher_earned_runs
    from analytics.fct_pitching_game
    group by season, team_id
),

game_lines as (  -- Retrosheet's, or MLB's for a season Retrosheet hasn't published
    select
        g.season, g.team_id, any_value(s.season_totals_source) as source,
        count(*) as games, sum(g.wins) as wins, sum(g.losses) as losses, sum(g.runs) as runs,
        sum(g.at_bats) as at_bats, sum(g.hits) as hits, sum(g.doubles) as doubles,
        sum(g.triples) as triples, sum(g.home_runs) as home_runs, sum(g.walks) as walks,
        sum(g.strikeouts) as strikeouts, sum(g.stolen_bases) as stolen_bases,
        sum(g.caught_stealing) as caught_stealing, sum(g.hit_by_pitch) as hit_by_pitch,
        sum(g.sacrifice_flies) as sacrifice_flies,
        any_value(p.complete_games) as complete_games, any_value(p.saves) as saves,
        sum(g.outs_pitched) as outs_pitched, sum(g.hits_allowed) as hits_allowed,
        sum(g.runs_allowed) as runs_allowed,
        any_value(p.pitcher_earned_runs) as pitcher_earned_runs,
        sum(g.home_runs_allowed) as home_runs_allowed, sum(g.walks_allowed) as walks_allowed,
        sum(g.pitcher_strikeouts) as pitcher_strikeouts, sum(g.errors) as errors,
        sum(g.double_plays) as double_plays
    from analytics.fct_team_game as g
    inner join analytics.season_sources as s
        on s.season = g.season and s.season_totals_source <> 'lahman'
    left join pitchers as p on p.season = g.season and p.team_id = g.team_id
    group by g.season, g.team_id
),

both_sources as (
    select * from lahman
    union all by name
    select * from game_lines
)

select
    b.season, b.team_id, t.league, t.division, b.source,
    b.games, b.wins, b.losses, b.runs, b.at_bats, b.hits, b.doubles, b.triples, b.home_runs,
    b.walks, b.strikeouts, b.stolen_bases, b.caught_stealing, b.hit_by_pitch, b.sacrifice_flies,
    b.complete_games, b.saves, b.outs_pitched, b.hits_allowed, b.runs_allowed,
    b.pitcher_earned_runs, b.home_runs_allowed, b.walks_allowed, b.pitcher_strikeouts,
    b.errors, b.double_plays
from both_sources as b
left join analytics.dim_teams as t on t.season = b.season and t.team_id = b.team_id
order by b.season, b.team_id
