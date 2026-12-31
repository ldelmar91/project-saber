-- metrics.player_roles: whether each player who appeared in a season is two-way, a pitcher or a
-- batter. It orders a player's lines; it is not a stat.
-- Grain: one row per player who batted or pitched in $season. Key: player_id.
-- Params: $season.
-- Source: Retrosheet's game lines (context/metrics.md, decision 8). MLB's two-way rule: at
-- least 20 innings pitched (60 outs) and at least 20 games with 3 or more plate appearances,
-- in $season or the season before (when it is loaded). Anyone else is a pitcher if he pitched
-- in more games than he had a plate appearance in, and a batter if not. Always the whole
-- season, so a role never depends on a date range.
with batting as (
    select
        season, player_id,
        count(*) filter (where plate_appearances > 0) as batting_games,
        count(*) filter (where plate_appearances >= 3) as games_with_3_pa
    from analytics.fct_batting_game
    where season between $season - 1 and $season
    group by season, player_id
),

pitching as (
    select season, player_id, count(*) as pitching_games, sum(outs_pitched) as outs_pitched
    from analytics.fct_pitching_game
    where season between $season - 1 and $season
    group by season, player_id
),

seasons as (
    select
        coalesce(b.season, p.season) as season,
        coalesce(b.player_id, p.player_id) as player_id,
        coalesce(b.batting_games, 0) as batting_games,
        coalesce(b.games_with_3_pa, 0) as games_with_3_pa,
        coalesce(p.pitching_games, 0) as pitching_games,
        coalesce(p.outs_pitched, 0) as outs_pitched
    from batting as b
    full join pitching as p on p.season = b.season and p.player_id = b.player_id
),

rule as (
    select *, outs_pitched >= 60 and games_with_3_pa >= 20 as meets_two_way_rule
    from seasons
),

previous_season as (
    select player_id, meets_two_way_rule from rule where season = $season - 1
)

select
    r.player_id,
    pl.player_name,
    case
        when r.meets_two_way_rule or coalesce(ps.meets_two_way_rule, false) then 'two_way'
        when r.pitching_games > r.batting_games then 'pitcher'
        else 'batter'
    end as role,
    r.batting_games,
    r.games_with_3_pa,
    r.pitching_games,
    r.outs_pitched,
    (select s.games_source from analytics.season_sources as s where s.season = $season) as source
from rule as r
left join previous_season as ps on ps.player_id = r.player_id
left join analytics.dim_players as pl on pl.player_id = r.player_id
where r.season = $season
order by pl.player_name, r.player_id
