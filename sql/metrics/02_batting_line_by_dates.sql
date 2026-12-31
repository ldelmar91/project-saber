-- metrics.batting_line_by_dates: each player's batting line between two dates, inclusive.
-- Grain: one row per player, or per player and team when $by_team is true.
-- Params: $start_date, $end_date, $by_team.
-- Source: Retrosheet game tables. G counts games with a batting line, including games with no
-- plate appearance; PA include times reached on interference.
-- Rates come from summed counts, and are null when the denominator is zero.
with stints as (
    select
        player_id, team_id, min(game_date) as first_game,
        count(*) as games, sum(plate_appearances) as plate_appearances,
        sum(at_bats) as at_bats, sum(runs) as runs, sum(hits) as hits,
        sum(doubles) as doubles, sum(triples) as triples, sum(home_runs) as home_runs,
        sum(runs_batted_in) as runs_batted_in, sum(stolen_bases) as stolen_bases,
        sum(caught_stealing) as caught_stealing, sum(walks) as walks,
        sum(strikeouts) as strikeouts, sum(hit_by_pitch) as hit_by_pitch,
        sum(sacrifice_flies) as sacrifice_flies
    from analytics.fct_batting_game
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
        sum(games) as games, sum(plate_appearances) as plate_appearances,
        sum(at_bats) as at_bats, sum(runs) as runs, sum(hits) as hits,
        sum(doubles) as doubles, sum(triples) as triples, sum(home_runs) as home_runs,
        sum(runs_batted_in) as runs_batted_in, sum(stolen_bases) as stolen_bases,
        sum(caught_stealing) as caught_stealing, sum(walks) as walks,
        sum(strikeouts) as strikeouts, sum(hit_by_pitch) as hit_by_pitch,
        sum(sacrifice_flies) as sacrifice_flies
    from named_stints
    group by all
),

rates as (
    select
        *,
        hits / nullif(at_bats, 0) as batting_average,
        (hits + walks + hit_by_pitch)
            / nullif(at_bats + walks + hit_by_pitch + sacrifice_flies, 0) as on_base_percentage,
        (hits + doubles + 2 * triples + 3 * home_runs) / nullif(at_bats, 0) as slugging_percentage
    from lines
)

select
    r.player_id, p.player_name, r.team_id, r.teams, r.team_codes,
    r.games, r.plate_appearances, r.at_bats, r.runs, r.hits, r.doubles, r.triples, r.home_runs,
    r.runs_batted_in, r.stolen_bases, r.caught_stealing, r.walks, r.strikeouts,
    round(r.batting_average, 3) as batting_average,
    round(r.on_base_percentage, 3) as on_base_percentage,
    round(r.slugging_percentage, 3) as slugging_percentage,
    round(r.on_base_percentage + r.slugging_percentage, 3) as on_base_plus_slugging,
    (
        select string_agg(distinct s.games_source, ' and ' order by s.games_source)
        from analytics.season_sources as s
        where s.season between year($start_date) and year($end_date)
    ) as source
from rates as r
left join analytics.dim_players as p on p.player_id = r.player_id
order by p.player_name, r.player_id, r.teams
