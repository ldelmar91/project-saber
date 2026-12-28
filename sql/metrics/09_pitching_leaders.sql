-- metrics.pitching_leaders: the top pitchers in one season for one stat.
-- Grain: one row per player in the top $limit, plus anyone tied with the last of them.
-- Params: $season; $stat (earned_run_average, whip, pitcher_strikeouts, wins, saves,
-- innings_pitched); $league (MLB, AL or NL); $limit.
-- Source: analytics.fct_pitching_season_totals (whichever source analytics.season_sources
-- names). A league leaderboard counts only stats earned for that league's teams.
-- ERA and WHIP list only qualified pitchers, lowest first: outs_pitched >= 3 * team_games, where
-- team_games is the most games any of the player's counted teams played (context/metrics.md).
-- For innings_pitched, value is outs_pitched, so 162.1 innings rank as 487 outs; show the
-- innings_pitched column. Ties at the displayed precision share a rank.
with stints as (
    select p.*, tt.games as team_games
    from analytics.fct_pitching_season_totals as p
    inner join analytics.fct_team_season_totals as tt
        on tt.season = p.season and tt.team_id = p.team_id
    where p.season = $season and ($league = 'MLB' or p.league = $league)
),

players as (
    select
        s.player_id, s.source,
        string_agg(coalesce(t.team_name, s.team_id), ', ' order by s.team_order) as teams,
        string_agg(coalesce(t.bbref_team_id, s.team_id), ', ' order by s.team_order) as team_codes,
        max(s.team_games) as team_games,
        sum(s.games) as games, sum(s.games_started) as games_started, sum(s.wins) as wins,
        sum(s.losses) as losses, sum(s.saves) as saves, sum(s.outs_pitched) as outs_pitched,
        sum(s.hits_allowed) as hits_allowed, sum(s.earned_runs) as earned_runs,
        sum(s.walks_allowed) as walks_allowed, sum(s.pitcher_strikeouts) as pitcher_strikeouts
    from stints as s
    left join analytics.dim_teams as t on t.season = s.season and t.team_id = s.team_id
    group by s.player_id, s.source
),

stat_values as (
    select
        *,
        3 * team_games as qualifying_outs,
        round(27 * earned_runs / nullif(outs_pitched, 0), 2) as earned_run_average,
        round(3 * (walks_allowed + hits_allowed) / nullif(outs_pitched, 0), 2) as whip,
        $stat in ('earned_run_average', 'whip') as is_rate_stat
    from players
),

chosen as (
    select
        *,
        case $stat
            when 'earned_run_average' then earned_run_average
            when 'whip' then whip
            when 'pitcher_strikeouts' then pitcher_strikeouts
            when 'wins' then wins
            when 'saves' then saves
            when 'innings_pitched' then outs_pitched
        end::double as value
    from stat_values
),

ranked as (
    select *, rank() over (order by if(is_rate_stat, value, -value)) as rank
    from chosen
    where value is not null
        and (not is_rate_stat or outs_pitched >= qualifying_outs)
)

select
    r.rank, r.player_id, p.player_name, r.teams, r.team_codes, $stat as stat, r.value,
    r.games, r.games_started, r.wins, r.losses, r.saves, r.outs_pitched, r.qualifying_outs,
    (r.outs_pitched // 3)::varchar || '.' || (r.outs_pitched % 3)::varchar as innings_pitched,
    r.pitcher_strikeouts, r.earned_run_average, r.whip,
    r.source
from ranked as r
left join analytics.dim_players as p on p.player_id = r.player_id
where r.rank <= $limit
order by r.rank, p.player_name
