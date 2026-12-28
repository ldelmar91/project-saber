-- metrics.batting_season_line: each player's batting line for whole seasons.
-- Grain: one row per season and player, or per season, player and team when $by_team is true.
-- Params: $first_season, $last_season, $by_team.
-- Source: Lahman's season tables for a season Lahman fully covers (a team row for every team
-- Retrosheet has), otherwise the Retrosheet game tables (context/metrics.md, decision 1). The
-- choice is per season, never per player, and the source column names it. Retrosheet's PA
-- include times reached on interference, which Lahman's PA miss.
-- Rates come from summed counts, and are null when the denominator is zero.
with team_counts as (
    select season, count(*) as lahman_teams, 0 as retrosheet_teams
    from analytics.fct_team_season
    where season between $first_season and $last_season
    group by season
    union all
    select season, 0, count(distinct team_id)
    from analytics.fct_team_game
    where season between $first_season and $last_season
    group by season
),

season_sources as (
    select
        season,
        if(sum(lahman_teams) > 0 and sum(lahman_teams) >= sum(retrosheet_teams),
            'lahman', 'retrosheet') as source
    from team_counts
    group by season
),

lahman_stints as (
    select
        b.season, b.player_id, b.team_id, b.stint as team_order, s.source,
        b.games, b.plate_appearances, b.at_bats, b.runs, b.hits, b.doubles, b.triples,
        b.home_runs, b.runs_batted_in, b.stolen_bases, b.caught_stealing, b.walks,
        b.strikeouts, b.hit_by_pitch, b.sacrifice_flies
    from analytics.fct_batting_season as b
    inner join season_sources as s on s.season = b.season and s.source = 'lahman'
),

retrosheet_stints as (
    select
        b.season, b.player_id, b.team_id,
        row_number() over (partition by b.season, b.player_id order by min(b.game_date), b.team_id)
            as team_order,
        s.source,
        count(*) as games, sum(b.plate_appearances) as plate_appearances,
        sum(b.at_bats) as at_bats, sum(b.runs) as runs, sum(b.hits) as hits,
        sum(b.doubles) as doubles, sum(b.triples) as triples, sum(b.home_runs) as home_runs,
        sum(b.runs_batted_in) as runs_batted_in, sum(b.stolen_bases) as stolen_bases,
        sum(b.caught_stealing) as caught_stealing, sum(b.walks) as walks,
        sum(b.strikeouts) as strikeouts, sum(b.hit_by_pitch) as hit_by_pitch,
        sum(b.sacrifice_flies) as sacrifice_flies
    from analytics.fct_batting_game as b
    inner join season_sources as s on s.season = b.season and s.source = 'retrosheet'
    group by b.season, b.player_id, b.team_id, s.source
),

stints as (
    select * from lahman_stints
    union all by name
    select * from retrosheet_stints
),

lines as (
    select
        st.season, st.player_id, if($by_team, st.team_id, null) as team_id, st.source,
        string_agg(coalesce(t.team_name, st.team_id), ', ' order by st.team_order) as teams,
        sum(st.games) as games, sum(st.plate_appearances) as plate_appearances,
        sum(st.at_bats) as at_bats, sum(st.runs) as runs, sum(st.hits) as hits,
        sum(st.doubles) as doubles, sum(st.triples) as triples, sum(st.home_runs) as home_runs,
        sum(st.runs_batted_in) as runs_batted_in, sum(st.stolen_bases) as stolen_bases,
        sum(st.caught_stealing) as caught_stealing, sum(st.walks) as walks,
        sum(st.strikeouts) as strikeouts, sum(st.hit_by_pitch) as hit_by_pitch,
        sum(st.sacrifice_flies) as sacrifice_flies
    from stints as st
    left join analytics.dim_teams as t on t.season = st.season and t.team_id = st.team_id
    group by all
),

rates as (
    select
        *,
        hits / nullif(at_bats, 0) as batting_average,
        (hits + walks + hit_by_pitch)
            / nullif(at_bats + walks + hit_by_pitch + sacrifice_flies, 0) as on_base_percentage,
        (hits + doubles + 2 * triples + 3 * home_runs) / nullif(at_bats, 0) as slugging_percentage
    from lines
)

select
    r.season, r.player_id, p.player_name, r.team_id, r.teams,
    r.games, r.plate_appearances, r.at_bats, r.runs, r.hits, r.doubles, r.triples, r.home_runs,
    r.runs_batted_in, r.stolen_bases, r.caught_stealing, r.walks, r.strikeouts,
    round(r.batting_average, 3) as batting_average,
    round(r.on_base_percentage, 3) as on_base_percentage,
    round(r.slugging_percentage, 3) as slugging_percentage,
    round(r.on_base_percentage + r.slugging_percentage, 3) as on_base_plus_slugging,
    r.source
from rates as r
left join analytics.dim_players as p on p.player_id = r.player_id
order by r.season, p.player_name, r.player_id, r.teams
