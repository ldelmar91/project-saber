-- analytics.fct_batting_season_totals: each player's batting totals for a season with one team,
-- from whichever source analytics.season_sources names for the season (context/metrics.md,
-- decision 1). Season metrics and the agent read this table, so they never choose a source.
-- Grain: one row per season, player and team. Key: (season, player_id, team_id).
-- A player who left a team and came back has one row for it: Lahman's stints with the same team
-- are added together, because Retrosheet's game lines can't tell them apart.
-- team_order numbers a player's teams in the order he joined them. league is the team's league.
-- Holds only the stats check 2 shows both sources agree on. Retrosheet's PA include times
-- reached on interference, which Lahman's PA miss (design doc section 5).
create or replace table analytics.fct_batting_season_totals as
with lahman as (
    select
        b.season, b.player_id, b.team_id, any_value(b.league) as league,
        min(b.stint) as first_stint, 'lahman' as source,
        sum(b.games) as games, sum(b.plate_appearances) as plate_appearances,
        sum(b.at_bats) as at_bats, sum(b.runs) as runs, sum(b.hits) as hits,
        sum(b.doubles) as doubles, sum(b.triples) as triples, sum(b.home_runs) as home_runs,
        sum(b.runs_batted_in) as runs_batted_in, sum(b.stolen_bases) as stolen_bases,
        sum(b.caught_stealing) as caught_stealing, sum(b.walks) as walks,
        sum(b.intentional_walks) as intentional_walks, sum(b.strikeouts) as strikeouts,
        sum(b.hit_by_pitch) as hit_by_pitch, sum(b.sacrifice_hits) as sacrifice_hits,
        sum(b.sacrifice_flies) as sacrifice_flies,
        sum(b.grounded_into_double_plays) as grounded_into_double_plays
    from analytics.fct_batting_season as b
    inner join analytics.season_sources as s
        on s.season = b.season and s.season_totals_source = 'lahman'
    group by b.season, b.player_id, b.team_id
),

game_lines as (  -- Retrosheet's, or MLB's for a season Retrosheet hasn't published
    select
        b.season, b.player_id, b.team_id, any_value(t.league) as league,
        min(b.game_date) as first_game, any_value(s.season_totals_source) as source,
        count(*) as games, sum(b.plate_appearances) as plate_appearances,
        sum(b.at_bats) as at_bats, sum(b.runs) as runs, sum(b.hits) as hits,
        sum(b.doubles) as doubles, sum(b.triples) as triples, sum(b.home_runs) as home_runs,
        sum(b.runs_batted_in) as runs_batted_in, sum(b.stolen_bases) as stolen_bases,
        sum(b.caught_stealing) as caught_stealing, sum(b.walks) as walks,
        sum(b.intentional_walks) as intentional_walks, sum(b.strikeouts) as strikeouts,
        sum(b.hit_by_pitch) as hit_by_pitch, sum(b.sacrifice_hits) as sacrifice_hits,
        sum(b.sacrifice_flies) as sacrifice_flies,
        sum(b.grounded_into_double_plays) as grounded_into_double_plays
    from analytics.fct_batting_game as b
    inner join analytics.season_sources as s
        on s.season = b.season and s.season_totals_source <> 'lahman'
    left join analytics.dim_teams as t on t.season = b.season and t.team_id = b.team_id
    group by b.season, b.player_id, b.team_id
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
    games, plate_appearances, at_bats, runs, hits, doubles, triples, home_runs, runs_batted_in,
    stolen_bases, caught_stealing, walks, intentional_walks, strikeouts, hit_by_pitch,
    sacrifice_hits, sacrifice_flies, grounded_into_double_plays
from both_sources
order by season, player_id, team_order
