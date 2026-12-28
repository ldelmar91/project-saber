-- metrics.pitching_season_line: each player's pitching line for whole seasons.
-- Grain: one row per season and player, or per season, player and team when $by_team is true.
-- Params: $first_season, $last_season, $by_team.
-- Source: analytics.fct_pitching_season_totals, which holds whichever source
-- analytics.season_sources names for each season (context/metrics.md, decision 1). The source
-- column names it.
-- innings_pitched is for display only (487 outs show as 162.1); rank by outs_pitched.
-- Rates come from summed counts, and are null when no outs were recorded.
with lines as (
    select
        p.season, p.player_id, if($by_team, p.team_id, null) as team_id, p.source,
        string_agg(coalesce(t.team_name, p.team_id), ', ' order by p.team_order) as teams,
        string_agg(coalesce(t.bbref_team_id, p.team_id), ', ' order by p.team_order) as team_codes,
        sum(p.games) as games, sum(p.games_started) as games_started, sum(p.wins) as wins,
        sum(p.losses) as losses, sum(p.saves) as saves, sum(p.outs_pitched) as outs_pitched,
        sum(p.hits_allowed) as hits_allowed, sum(p.runs_allowed) as runs_allowed,
        sum(p.earned_runs) as earned_runs, sum(p.home_runs_allowed) as home_runs_allowed,
        sum(p.walks_allowed) as walks_allowed, sum(p.pitcher_strikeouts) as pitcher_strikeouts
    from analytics.fct_pitching_season_totals as p
    left join analytics.dim_teams as t on t.season = p.season and t.team_id = p.team_id
    where p.season between $first_season and $last_season
    group by all
)

select
    l.season, l.player_id, p.player_name, l.team_id, l.teams, l.team_codes,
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
