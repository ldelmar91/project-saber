-- metrics.pitching_line_by_dates: each player's pitching line between two dates, inclusive.
-- Grain: one row per player, or per player and team when $by_team is true.
-- Params: $start_date, $end_date, $by_team.
-- Source: Retrosheet game tables. G counts games the player pitched in.
-- innings_pitched is for display only (487 outs show as 162.1); rank by outs_pitched.
-- Rates come from summed counts, and are null when no outs were recorded.
with stints as (
    select
        player_id, team_id, min(game_date) as first_game,
        count(*) as games, sum(games_started) as games_started, sum(wins) as wins,
        sum(losses) as losses, sum(saves) as saves, sum(outs_pitched) as outs_pitched,
        sum(hits_allowed) as hits_allowed, sum(runs_allowed) as runs_allowed,
        sum(earned_runs) as earned_runs, sum(home_runs_allowed) as home_runs_allowed,
        sum(walks_allowed) as walks_allowed, sum(pitcher_strikeouts) as pitcher_strikeouts
    from analytics.fct_pitching_game
    where game_date between $start_date and $end_date
    group by player_id, team_id
),

-- Team names come from the season each stint started in.
named_stints as (
    select st.*, coalesce(t.team_name, st.team_id) as team_name,
        coalesce(t.bbref_team_id, st.team_id) as team_code
    from stints as st
    left join analytics.dim_teams as t
        on t.season = year(st.first_game) and t.team_id = st.team_id
),

lines as (
    select
        player_id, if($by_team, team_id, null) as team_id,
        string_agg(distinct team_name, ', ' order by team_name) as teams,
        string_agg(team_code, ', ' order by team_name) as team_codes,
        sum(games) as games, sum(games_started) as games_started, sum(wins) as wins,
        sum(losses) as losses, sum(saves) as saves, sum(outs_pitched) as outs_pitched,
        sum(hits_allowed) as hits_allowed, sum(runs_allowed) as runs_allowed,
        sum(earned_runs) as earned_runs, sum(home_runs_allowed) as home_runs_allowed,
        sum(walks_allowed) as walks_allowed, sum(pitcher_strikeouts) as pitcher_strikeouts
    from named_stints
    group by all
)

select
    l.player_id, p.player_name, l.team_id, l.teams, l.team_codes,
    l.games, l.games_started, l.wins, l.losses, l.saves, l.outs_pitched,
    (l.outs_pitched // 3)::varchar || '.' || (l.outs_pitched % 3)::varchar as innings_pitched,
    l.hits_allowed, l.runs_allowed, l.earned_runs, l.home_runs_allowed, l.walks_allowed,
    l.pitcher_strikeouts,
    round(27 * l.earned_runs / nullif(l.outs_pitched, 0), 2) as earned_run_average,
    round(3 * (l.walks_allowed + l.hits_allowed) / nullif(l.outs_pitched, 0), 2) as whip,
    (
        select string_agg(distinct s.games_source, ' and ' order by s.games_source)
        from analytics.season_sources as s
        where s.season between year($start_date) and year($end_date)
    ) as source
from lines as l
left join analytics.dim_players as p on p.player_id = l.player_id
order by p.player_name, l.player_id, l.teams
