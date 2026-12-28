-- metrics.advanced_leaders: the top players in one season for one FanGraphs stat.
-- Grain: one row per player in the top $limit, plus anyone tied with the last of them.
-- Params: $season; $stat (fwar, batting_fwar, pitching_fwar, woba, wrc_plus, fip); $limit. MLB-wide only, because FanGraphs
-- combines a traded player's stints (context/metrics.md, decision 4).
-- Source: FanGraphs (fct_advanced_batting_season and fct_advanced_pitching_season). fwar is
-- batting plus pitching and has no qualifier. woba and wrc_plus list only qualified batters
-- (plate_appearances >= round(3.1 * team_games)); fip lists only qualified pitchers
-- (outs_pitched >= 3 * team_games), lowest first. team_games is the most games any of the
-- player's teams played, from fct_team_season_totals; plate_appearances and outs_pitched come
-- from the season totals tables, which counts_source names. batting_fwar and pitching_fwar
-- rank one side of a two-way player's fWAR (decision 6) and, like fwar, have no qualifier.
-- Ties at the displayed precision share a rank: fWAR one place, wOBA three, wRC+ whole, FIP two.
-- earned_run_average and innings_pitched come from the season totals tables (decision 11).
with batting as (
    select * from analytics.fct_advanced_batting_season where season = $season
),

pitching as (
    select * from analytics.fct_advanced_pitching_season where season = $season
),

advanced as (
    select
        coalesce(b.player_id, p.player_id) as player_id,
        b.fwar as batting_fwar,
        p.fwar as pitching_fwar,
        b.woba,
        b.wrc_plus,
        p.fip
    from batting as b
    full join pitching as p on p.player_id = b.player_id
),

batting_counts as (
    select
        b.player_id, any_value(b.source) as source,
        sum(b.plate_appearances) as plate_appearances, max(tt.games) as team_games
    from analytics.fct_batting_season_totals as b
    inner join analytics.fct_team_season_totals as tt
        on tt.season = b.season and tt.team_id = b.team_id
    where b.season = $season
    group by b.player_id
),

pitching_counts as (
    select
        p.player_id, any_value(p.source) as source,
        sum(p.outs_pitched) as outs_pitched, sum(p.earned_runs) as earned_runs,
        max(tt.games) as team_games
    from analytics.fct_pitching_season_totals as p
    inner join analytics.fct_team_season_totals as tt
        on tt.season = p.season and tt.team_id = p.team_id
    where p.season = $season
    group by p.player_id
),

stints as (
    select player_id, team_id, team_order
    from analytics.fct_batting_season_totals where season = $season
    union all
    select player_id, team_id, team_order
    from analytics.fct_pitching_season_totals where season = $season
),

team_stints as (
    select player_id, team_id, min(team_order) as team_order
    from stints
    group by player_id, team_id
),

teams as (
    select
        s.player_id,
        string_agg(coalesce(t.team_name, s.team_id), ', ' order by s.team_order) as teams,
        string_agg(coalesce(t.bbref_team_id, s.team_id), ', ' order by s.team_order) as team_codes
    from team_stints as s
    left join analytics.dim_teams as t on t.season = $season and t.team_id = s.team_id
    group by s.player_id
),

stat_values as (
    select
        a.*,
        bc.plate_appearances,
        round(3.1 * bc.team_games)::integer as qualifying_plate_appearances,
        pc.outs_pitched,
        pc.earned_runs,
        3 * pc.team_games as qualifying_outs,
        coalesce(bc.source, pc.source) as counts_source,
        round(
            if(
                a.batting_fwar is null and a.pitching_fwar is null,
                null,
                coalesce(a.batting_fwar, 0) + coalesce(a.pitching_fwar, 0)
            ),
            1
        ) as fwar
    from advanced as a
    left join batting_counts as bc on bc.player_id = a.player_id
    left join pitching_counts as pc on pc.player_id = a.player_id
),

chosen as (
    select
        *,
        case $stat
            when 'fwar' then fwar
            when 'batting_fwar' then round(batting_fwar, 1)
            when 'pitching_fwar' then round(pitching_fwar, 1)
            when 'woba' then round(woba, 3)
            when 'wrc_plus' then round(wrc_plus)
            when 'fip' then round(fip, 2)
        end::double as value,
        case $stat
            when 'woba' then plate_appearances >= qualifying_plate_appearances
            when 'wrc_plus' then plate_appearances >= qualifying_plate_appearances
            when 'fip' then outs_pitched >= qualifying_outs
            else true
        end as is_qualified
    from stat_values
),

ranked as (
    select *, rank() over (order by if($stat = 'fip', value, -value)) as rank
    from chosen
    where value is not null and is_qualified
)

select
    r.rank, r.player_id, p.player_name, tm.teams, tm.team_codes, $stat as stat, r.value,
    round(r.batting_fwar, 1) as batting_fwar, round(r.pitching_fwar, 1) as pitching_fwar, r.fwar,
    round(r.woba, 3) as woba, round(r.wrc_plus)::integer as wrc_plus, round(r.fip, 2) as fip,
    round(27 * r.earned_runs / nullif(r.outs_pitched, 0), 2) as earned_run_average,
    r.plate_appearances, r.qualifying_plate_appearances, r.outs_pitched, r.qualifying_outs,
    (nullif(r.outs_pitched, 0) // 3)::varchar || '.' || (r.outs_pitched % 3)::varchar
        as innings_pitched,
    r.counts_source,
    'fangraphs' as source
from ranked as r
left join analytics.dim_players as p on p.player_id = r.player_id
left join teams as tm on tm.player_id = r.player_id
where r.rank <= $limit
order by r.rank, p.player_name
