-- metrics.pitching_leaders_by_dates: the top pitchers between two dates for one stat.
-- Grain: one row per player in the top $limit, plus anyone tied with the last of them.
-- Params: $start_date, $end_date (inclusive); $stat, $league and $limit as in pitching_leaders.
-- Source: Retrosheet game tables. League comes from each team's season in dim_teams.
-- ERA and WHIP list only qualified pitchers, lowest first: outs_pitched >= 3 * team_games, where
-- team_games is the most games any of the player's counted teams played between the dates.
-- For innings_pitched, value is outs_pitched; show the innings_pitched column.
-- Ties at the displayed precision share a rank.
with team_games as (
    select team_id, season, count(*) as team_games
    from analytics.fct_team_game
    where game_date between $start_date and $end_date
    group by team_id, season
),

stints as (
    select
        p.player_id, p.team_id, p.season, t.team_name, t.bbref_team_id as team_code, tg.team_games,
        min(p.game_date) as first_game,
        count(*) as games, sum(p.games_started) as games_started, sum(p.wins) as wins,
        sum(p.losses) as losses, sum(p.saves) as saves, sum(p.outs_pitched) as outs_pitched,
        sum(p.hits_allowed) as hits_allowed, sum(p.earned_runs) as earned_runs,
        sum(p.walks_allowed) as walks_allowed, sum(p.pitcher_strikeouts) as pitcher_strikeouts
    from analytics.fct_pitching_game as p
    inner join team_games as tg on tg.team_id = p.team_id and tg.season = p.season
    left join analytics.dim_teams as t on t.season = p.season and t.team_id = p.team_id
    where p.game_date between $start_date and $end_date
        and ($league = 'MLB' or t.league = $league)
    group by p.player_id, p.team_id, p.season, t.team_name, t.bbref_team_id, tg.team_games
),

players as (
    select
        player_id,
        string_agg(coalesce(team_name, team_id), ', ' order by first_game) as teams,
        string_agg(coalesce(team_code, team_id), ', ' order by first_game) as team_codes,
        max(team_games) as team_games,
        sum(games) as games, sum(games_started) as games_started, sum(wins) as wins,
        sum(losses) as losses, sum(saves) as saves, sum(outs_pitched) as outs_pitched,
        sum(hits_allowed) as hits_allowed, sum(earned_runs) as earned_runs,
        sum(walks_allowed) as walks_allowed, sum(pitcher_strikeouts) as pitcher_strikeouts
    from stints
    group by player_id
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
    (
        select string_agg(distinct s.games_source, ' and ' order by s.games_source)
        from analytics.season_sources as s
        where s.season between year($start_date) and year($end_date)
    ) as source
from ranked as r
left join analytics.dim_players as p on p.player_id = r.player_id
where r.rank <= $limit
order by r.rank, p.player_name
