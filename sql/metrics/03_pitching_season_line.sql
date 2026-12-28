-- metrics.pitching_season_line: each player's pitching line for whole seasons.
-- Grain: one row per season and player, or per season, player and team when $by_team is true.
-- Params: $first_season, $last_season, $by_team.
-- Source: Lahman's season tables for a season Lahman fully covers (a team row for every team
-- Retrosheet has), otherwise the Retrosheet game tables (context/metrics.md, decision 1). The
-- choice is per season, never per player, and the source column names it.
-- innings_pitched is for display only (487 outs show as 162.1); rank by outs_pitched.
-- Rates come from summed counts, and are null when no outs were recorded.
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
        p.season, p.player_id, p.team_id, p.stint as team_order, s.source,
        p.games, p.games_started, p.wins, p.losses, p.saves, p.outs_pitched, p.hits_allowed,
        p.runs_allowed, p.earned_runs, p.home_runs_allowed, p.walks_allowed,
        p.pitcher_strikeouts
    from analytics.fct_pitching_season as p
    inner join season_sources as s on s.season = p.season and s.source = 'lahman'
),

retrosheet_stints as (
    select
        p.season, p.player_id, p.team_id,
        row_number() over (partition by p.season, p.player_id order by min(p.game_date), p.team_id)
            as team_order,
        s.source,
        count(*) as games, sum(p.games_started) as games_started, sum(p.wins) as wins,
        sum(p.losses) as losses, sum(p.saves) as saves, sum(p.outs_pitched) as outs_pitched,
        sum(p.hits_allowed) as hits_allowed, sum(p.runs_allowed) as runs_allowed,
        sum(p.earned_runs) as earned_runs, sum(p.home_runs_allowed) as home_runs_allowed,
        sum(p.walks_allowed) as walks_allowed, sum(p.pitcher_strikeouts) as pitcher_strikeouts
    from analytics.fct_pitching_game as p
    inner join season_sources as s on s.season = p.season and s.source = 'retrosheet'
    group by p.season, p.player_id, p.team_id, s.source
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
        sum(st.games) as games, sum(st.games_started) as games_started, sum(st.wins) as wins,
        sum(st.losses) as losses, sum(st.saves) as saves, sum(st.outs_pitched) as outs_pitched,
        sum(st.hits_allowed) as hits_allowed, sum(st.runs_allowed) as runs_allowed,
        sum(st.earned_runs) as earned_runs, sum(st.home_runs_allowed) as home_runs_allowed,
        sum(st.walks_allowed) as walks_allowed, sum(st.pitcher_strikeouts) as pitcher_strikeouts
    from stints as st
    left join analytics.dim_teams as t on t.season = st.season and t.team_id = st.team_id
    group by all
)

select
    l.season, l.player_id, p.player_name, l.team_id, l.teams,
    l.games, l.games_started, l.wins, l.losses, l.saves, l.outs_pitched,
    (l.outs_pitched // 3)::varchar || '.' || (l.outs_pitched % 3)::varchar as innings_pitched,
    l.hits_allowed, l.runs_allowed, l.earned_runs, l.home_runs_allowed, l.walks_allowed,
    l.pitcher_strikeouts,
    round(27 * l.earned_runs / nullif(l.outs_pitched, 0), 2) as earned_run_average,
    round(3 * (l.walks_allowed + l.hits_allowed) / nullif(l.outs_pitched, 0), 2) as whip,
    l.source
from lines as l
left join analytics.dim_players as p on p.player_id = l.player_id
order by l.season, p.player_name, l.player_id, l.teams
