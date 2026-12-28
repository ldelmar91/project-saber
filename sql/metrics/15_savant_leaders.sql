-- metrics.savant_leaders: the top batters, or pitchers by what they allowed, in one season for
-- one Savant stat.
-- Grain: one row per player in the top $limit, plus anyone tied with the last of them.
-- Params: $season; $role ('batter' or 'pitcher'); $stat (xwoba, average_exit_velocity,
-- hard_hit_rate); $league (MLB, AL or NL); $limit.
-- pitches is every pitch seen (batters) or thrown (pitchers) in the period (decision 12).
-- Source: Baseball Savant (fct_pitches), with the formulas in savant_season_line. Batters rank
-- highest first; pitchers rank lowest first, because they allowed it.
-- Every stat lists only qualified players, as the other rate stats do (context/metrics.md):
-- batters need plate_appearances >= round(3.1 * team_games), pitchers outs_pitched >=
-- 3 * team_games. Those counts come from the season totals tables (counts_source names which)
-- and team_games from fct_team_season_totals: the most games any of the player's counted teams
-- played. A league leaderboard counts only pitches and stats for that league's teams.
-- Ties at the displayed precision share a rank. Pitcher rows also show innings_pitched, for
-- display only (487 outs show as 162.1).
with counting_stints as (
    select b.player_id, b.source, b.plate_appearances as opportunities, tt.games as team_games
    from analytics.fct_batting_season_totals as b
    inner join analytics.fct_team_season_totals as tt
        on tt.season = b.season and tt.team_id = b.team_id
    where $role = 'batter' and b.season = $season and ($league = 'MLB' or b.league = $league)
    union all
    select p.player_id, p.source, p.outs_pitched, tt.games
    from analytics.fct_pitching_season_totals as p
    inner join analytics.fct_team_season_totals as tt
        on tt.season = p.season and tt.team_id = p.team_id
    where $role = 'pitcher' and p.season = $season and ($league = 'MLB' or p.league = $league)
),

qualifying as (
    select
        player_id, any_value(source) as counts_source,
        sum(opportunities) as opportunities,
        if($role = 'batter', round(3.1 * max(team_games)), 3 * max(team_games))::integer
            as qualifying_opportunities
    from counting_stints
    group by player_id
),

pitches as (
    select
        p.game_date, p.pitch_result, p.exit_velocity, p.is_bunt, p.is_hard_hit,
        p.expected_woba_value, p.expected_woba_denominator,
        if($role = 'batter', p.batter_id, p.pitcher_id) as player_id,
        if($role = 'batter', p.batting_team_id, p.fielding_team_id) as team_id
    from analytics.fct_pitches as p
    where p.season = $season
),

stints as (
    select
        p.player_id, p.team_id,
        any_value(t.team_name) as team_name, any_value(t.bbref_team_id) as team_code,
        min(p.game_date) as first_pitch,
        count(*) as pitches,
        count(*) filter (where p.pitch_result = 'in_play') as balls_in_play,
        count(p.exit_velocity) filter (where not p.is_bunt) as measured_balls_in_play,
        sum(p.exit_velocity) filter (where not p.is_bunt) as exit_velocity_sum,
        sum(p.is_hard_hit) as hard_hit_balls,
        sum(p.expected_woba_value) as expected_woba_value,
        sum(p.expected_woba_denominator) as expected_woba_denominator
    from pitches as p
    left join analytics.dim_teams as t on t.season = $season and t.team_id = p.team_id
    where $league = 'MLB' or t.league = $league
    group by p.player_id, p.team_id
),

players as (
    select
        player_id,
        string_agg(coalesce(team_name, team_id), ', ' order by first_pitch) as teams,
        string_agg(coalesce(team_code, team_id), ', ' order by first_pitch) as team_codes,
        sum(pitches) as pitches,
        sum(balls_in_play) as balls_in_play,
        sum(measured_balls_in_play) as measured_balls_in_play,
        sum(hard_hit_balls) as hard_hit_balls,
        round(sum(expected_woba_value) / nullif(sum(expected_woba_denominator), 0), 3) as xwoba,
        round(sum(exit_velocity_sum) / nullif(sum(measured_balls_in_play), 0), 1)
            as average_exit_velocity,
        round(100 * sum(hard_hit_balls) / nullif(sum(balls_in_play), 0), 1) as hard_hit_rate
    from stints
    group by player_id
),

chosen as (
    select
        s.*, q.counts_source, q.opportunities, q.qualifying_opportunities,
        case $stat
            when 'xwoba' then s.xwoba
            when 'average_exit_velocity' then s.average_exit_velocity
            when 'hard_hit_rate' then s.hard_hit_rate
        end::double as value
    from players as s
    inner join qualifying as q on q.player_id = s.player_id
    where q.opportunities >= q.qualifying_opportunities
),

ranked as (
    select *, rank() over (order by if($role = 'pitcher', value, -value)) as rank
    from chosen
    where value is not null
)

select
    r.rank, r.player_id, p.player_name, r.teams, r.team_codes,
    $role as role, $stat as stat, r.value,
    if($role = 'batter', r.opportunities, null) as plate_appearances,
    if($role = 'batter', r.qualifying_opportunities, null) as qualifying_plate_appearances,
    if($role = 'pitcher', r.opportunities, null) as outs_pitched,
    if($role = 'pitcher', r.qualifying_opportunities, null) as qualifying_outs,
    if(
        $role = 'pitcher',
        (r.opportunities // 3)::varchar || '.' || (r.opportunities % 3)::varchar,
        null
    ) as innings_pitched,
    r.pitches, r.balls_in_play, r.measured_balls_in_play, r.hard_hit_balls,
    r.xwoba, r.average_exit_velocity, r.hard_hit_rate,
    r.counts_source,
    'savant' as source
from ranked as r
left join analytics.dim_players as p on p.player_id = r.player_id
where r.rank <= $limit
order by r.rank, p.player_name
