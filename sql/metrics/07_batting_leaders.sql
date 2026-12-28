-- metrics.batting_leaders: the top batters in one season for one stat.
-- Grain: one row per player in the top $limit, plus anyone tied with the last of them.
-- Params: $season; $stat (batting_average, on_base_percentage, slugging_percentage,
-- on_base_plus_slugging, home_runs, runs_batted_in, stolen_bases); $league (MLB, AL or NL);
-- $limit.
-- Source: analytics.fct_batting_season_totals (whichever source analytics.season_sources names).
-- A league leaderboard counts only stats earned for that league's teams (design doc section 8).
-- Rate stats list only qualified players: plate_appearances >= round(3.1 * team_games), where
-- team_games is the most games any of the player's counted teams played (context/metrics.md).
-- Ties at the displayed precision share a rank. value is a double; counting stats are whole.
with stints as (
    select b.*, tt.games as team_games
    from analytics.fct_batting_season_totals as b
    inner join analytics.fct_team_season_totals as tt
        on tt.season = b.season and tt.team_id = b.team_id
    where b.season = $season and ($league = 'MLB' or b.league = $league)
),

players as (
    select
        s.player_id, s.source,
        string_agg(coalesce(t.team_name, s.team_id), ', ' order by s.team_order) as teams,
        string_agg(coalesce(t.bbref_team_id, s.team_id), ', ' order by s.team_order) as team_codes,
        max(s.team_games) as team_games,
        sum(s.games) as games, sum(s.plate_appearances) as plate_appearances,
        sum(s.at_bats) as at_bats, sum(s.hits) as hits, sum(s.doubles) as doubles,
        sum(s.triples) as triples, sum(s.home_runs) as home_runs,
        sum(s.runs_batted_in) as runs_batted_in, sum(s.stolen_bases) as stolen_bases,
        sum(s.walks) as walks, sum(s.hit_by_pitch) as hit_by_pitch,
        sum(s.sacrifice_flies) as sacrifice_flies
    from stints as s
    left join analytics.dim_teams as t on t.season = s.season and t.team_id = s.team_id
    group by s.player_id, s.source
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
    r.source
from ranked as r
left join analytics.dim_players as p on p.player_id = r.player_id
where r.rank <= $limit
order by r.rank, p.player_name
