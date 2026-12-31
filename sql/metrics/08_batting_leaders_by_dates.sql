-- metrics.batting_leaders_by_dates: the top batters between two dates for one stat.
-- Grain: one row per player in the top $limit, plus anyone tied with the last of them.
-- Params: $start_date, $end_date (inclusive); $stat, $league and $limit as in batting_leaders.
-- Source: Retrosheet game tables. League comes from each team's season in dim_teams.
-- Rate stats list only qualified players: plate_appearances >= round(3.1 * team_games), where
-- team_games is the most games any of the player's counted teams played between the dates.
-- Ties at the displayed precision share a rank. value is a double; counting stats are whole.
with team_games as (
    select team_id, season, count(*) as team_games
    from analytics.fct_team_game
    where game_date between $start_date and $end_date
    group by team_id, season
),

stints as (
    select
        b.player_id, b.team_id, b.season, t.team_name, t.bbref_team_id as team_code, tg.team_games,
        min(b.game_date) as first_game,
        count(*) as games, sum(b.plate_appearances) as plate_appearances,
        sum(b.at_bats) as at_bats, sum(b.hits) as hits, sum(b.doubles) as doubles,
        sum(b.triples) as triples, sum(b.home_runs) as home_runs,
        sum(b.runs_batted_in) as runs_batted_in, sum(b.stolen_bases) as stolen_bases,
        sum(b.walks) as walks, sum(b.hit_by_pitch) as hit_by_pitch,
        sum(b.sacrifice_flies) as sacrifice_flies
    from analytics.fct_batting_game as b
    inner join team_games as tg on tg.team_id = b.team_id and tg.season = b.season
    left join analytics.dim_teams as t on t.season = b.season and t.team_id = b.team_id
    where b.game_date between $start_date and $end_date
        and ($league = 'MLB' or t.league = $league)
    group by b.player_id, b.team_id, b.season, t.team_name, t.bbref_team_id, tg.team_games
),

players as (
    select
        player_id,
        string_agg(coalesce(team_name, team_id), ', ' order by first_game) as teams,
        string_agg(coalesce(team_code, team_id), ', ' order by first_game) as team_codes,
        max(team_games) as team_games,
        sum(games) as games, sum(plate_appearances) as plate_appearances,
        sum(at_bats) as at_bats, sum(hits) as hits, sum(doubles) as doubles,
        sum(triples) as triples, sum(home_runs) as home_runs,
        sum(runs_batted_in) as runs_batted_in, sum(stolen_bases) as stolen_bases,
        sum(walks) as walks, sum(hit_by_pitch) as hit_by_pitch,
        sum(sacrifice_flies) as sacrifice_flies
    from stints
    group by player_id
),

rates as (
    select
        *,
        hits / nullif(at_bats, 0) as batting_average,
        (hits + walks + hit_by_pitch)
            / nullif(at_bats + walks + hit_by_pitch + sacrifice_flies, 0) as on_base_percentage,
        (hits + doubles + 2 * triples + 3 * home_runs) / nullif(at_bats, 0) as slugging_percentage,
        round(3.1 * team_games)::integer as qualifying_plate_appearances
    from players
),

stat_values as (
    select
        *,
        case $stat
            when 'batting_average' then round(batting_average, 3)
            when 'on_base_percentage' then round(on_base_percentage, 3)
            when 'slugging_percentage' then round(slugging_percentage, 3)
            when 'on_base_plus_slugging' then round(on_base_percentage + slugging_percentage, 3)
            when 'home_runs' then home_runs
            when 'runs_batted_in' then runs_batted_in
            when 'stolen_bases' then stolen_bases
        end::double as value,
        $stat in (
            'batting_average', 'on_base_percentage', 'slugging_percentage',
            'on_base_plus_slugging'
        ) as is_rate_stat
    from rates
),

ranked as (
    select *, rank() over (order by value desc) as rank
    from stat_values
    where value is not null
        and (not is_rate_stat or plate_appearances >= qualifying_plate_appearances)
)

select
    r.rank, r.player_id, p.player_name, r.teams, r.team_codes, $stat as stat, r.value,
    r.games, r.plate_appearances, r.qualifying_plate_appearances, r.at_bats, r.hits,
    r.home_runs, r.runs_batted_in, r.stolen_bases,
    round(r.batting_average, 3) as batting_average,
    round(r.on_base_percentage, 3) as on_base_percentage,
    round(r.slugging_percentage, 3) as slugging_percentage,
    round(r.on_base_percentage + r.slugging_percentage, 3) as on_base_plus_slugging,
    (
        select string_agg(distinct s.games_source, ' and ' order by s.games_source)
        from analytics.season_sources as s
        where s.season between year($start_date) and year($end_date)
    ) as source
from ranked as r
left join analytics.dim_players as p on p.player_id = r.player_id
where r.rank <= $limit
order by r.rank, p.player_name
