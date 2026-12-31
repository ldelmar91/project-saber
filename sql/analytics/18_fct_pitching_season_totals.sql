-- analytics.fct_pitching_season_totals: each player's pitching totals for a season with one
-- team, from whichever source analytics.season_sources names for the season (context/metrics.md,
-- decision 1). Season metrics and the agent read this table, so they never choose a source.
-- Grain: one row per season, player and team. Key: (season, player_id, team_id).
-- A player who left a team and came back has one row for it: Lahman's stints with the same team
-- are added together, because Retrosheet's game lines can't tell them apart.
-- team_order numbers a player's teams in the order he joined them. league is the team's league.
-- Holds only the stats check 2 shows both sources agree on: no shutouts or double plays.
create or replace table analytics.fct_pitching_season_totals as
with lahman as (
    select
        p.season, p.player_id, p.team_id, any_value(p.league) as league,
        min(p.stint) as first_stint, 'lahman' as source,
        sum(p.games) as games, sum(p.games_started) as games_started,
        sum(p.games_finished) as games_finished, sum(p.complete_games) as complete_games,
        sum(p.wins) as wins, sum(p.losses) as losses, sum(p.saves) as saves,
        sum(p.outs_pitched) as outs_pitched, sum(p.batters_faced) as batters_faced,
        sum(p.hits_allowed) as hits_allowed, sum(p.runs_allowed) as runs_allowed,
        sum(p.earned_runs) as earned_runs, sum(p.home_runs_allowed) as home_runs_allowed,
        sum(p.walks_allowed) as walks_allowed,
        sum(p.intentional_walks_allowed) as intentional_walks_allowed,
        sum(p.pitcher_strikeouts) as pitcher_strikeouts, sum(p.hit_batters) as hit_batters,
        sum(p.wild_pitches) as wild_pitches, sum(p.balks) as balks,
        sum(p.sacrifice_hits_allowed) as sacrifice_hits_allowed,
        sum(p.sacrifice_flies_allowed) as sacrifice_flies_allowed
    from analytics.fct_pitching_season as p
    inner join analytics.season_sources as s
        on s.season = p.season and s.season_totals_source = 'lahman'
    group by p.season, p.player_id, p.team_id
),

game_lines as (  -- Retrosheet's, or MLB's for a season Retrosheet hasn't published
    select
        p.season, p.player_id, p.team_id, any_value(t.league) as league,
        min(p.game_date) as first_game, any_value(s.season_totals_source) as source,
        count(*) as games, sum(p.games_started) as games_started,
        sum(p.games_finished) as games_finished, sum(p.complete_games) as complete_games,
        sum(p.wins) as wins, sum(p.losses) as losses, sum(p.saves) as saves,
        sum(p.outs_pitched) as outs_pitched, sum(p.batters_faced) as batters_faced,
        sum(p.hits_allowed) as hits_allowed, sum(p.runs_allowed) as runs_allowed,
        sum(p.earned_runs) as earned_runs, sum(p.home_runs_allowed) as home_runs_allowed,
        sum(p.walks_allowed) as walks_allowed,
        sum(p.intentional_walks_allowed) as intentional_walks_allowed,
        sum(p.pitcher_strikeouts) as pitcher_strikeouts, sum(p.hit_batters) as hit_batters,
        sum(p.wild_pitches) as wild_pitches, sum(p.balks) as balks,
        sum(p.sacrifice_hits_allowed) as sacrifice_hits_allowed,
        sum(p.sacrifice_flies_allowed) as sacrifice_flies_allowed
    from analytics.fct_pitching_game as p
    inner join analytics.season_sources as s
        on s.season = p.season and s.season_totals_source <> 'lahman'
    left join analytics.dim_teams as t on t.season = p.season and t.team_id = p.team_id
    group by p.season, p.player_id, p.team_id
),

both_sources as (
    select
        * exclude (first_stint),
        row_number() over (partition by season, player_id order by first_stint) as team_order
    from lahman
    union all by name
    select
        * exclude (first_game),
        row_number() over (partition by season, player_id order by first_game, team_id)
            as team_order
    from game_lines
)

select
    season, player_id, team_id, league, team_order, source,
    games, games_started, games_finished, complete_games, wins, losses, saves, outs_pitched,
    batters_faced, hits_allowed, runs_allowed, earned_runs, home_runs_allowed, walks_allowed,
    intentional_walks_allowed, pitcher_strikeouts, hit_batters, wild_pitches, balks,
    sacrifice_hits_allowed, sacrifice_flies_allowed
from both_sources
order by season, player_id, team_order
