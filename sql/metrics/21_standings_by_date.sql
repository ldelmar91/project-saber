-- metrics.standings_by_date: each team's record at the end of every day, for the season chart.
-- Grain: one row per calendar date and team. Key: standings_date, team_id.
-- Params: $start_date, $end_date (inclusive, in one season; $start_date is the season's first
-- game date, so records count from opening day).
-- Source: Retrosheet's team game lines, as in 05_standings.sql, so the last date's W, L and
-- games_behind equal the division standings (context/metrics.md, decision 19).
-- A day off repeats the day before, a doubleheader counts once both games are in, and a
-- suspended game counts on game_date, the day it started. Every team that plays in the season
-- has a row from the first date, 0-0 until its first game.
-- games_above_500 is W - L. games_behind is measured from the division leader on that date.
-- Wild card (decisions 5 and 20): the rules of 05_standings.sql, applied to each date. Change
-- them in both files; tests/test_data_metrics.py compares the two. last_spot_above_500 is the
-- W - L of the last team holding a wild card in the league that day, on every row of the
-- league, and is null when teams tied for division leads hold every spot.
with days as (
    select unnest(generate_series($start_date::date, $end_date::date, interval 1 day))::date
        as standings_date
),

teams as (
    select distinct season, team_id
    from analytics.fct_team_game
    where season = year($start_date::date)
),

team_days as (
    select team_id, game_date, sum(wins) as wins, sum(losses) as losses
    from analytics.fct_team_game
    where game_date between $start_date and $end_date
    group by team_id, game_date
),

records as (
    select
        d.standings_date, t.season, t.team_id,
        coalesce(sum(g.wins) over so_far, 0)::integer as wins,
        coalesce(sum(g.losses) over so_far, 0)::integer as losses
    from days as d
    cross join teams as t
    left join team_days as g on g.team_id = t.team_id and g.game_date = d.standings_date
    window so_far as (partition by t.team_id order by d.standings_date)
),

standings as (
    select
        r.standings_date, r.team_id, t.team_name, t.bbref_team_id as team_code,
        t.league, t.division,
        r.wins, r.losses, r.wins - r.losses as margin,
        coalesce(r.wins / nullif(r.wins + r.losses, 0), 0.5) as pct,
        max(r.wins - r.losses) over (partition by r.standings_date, t.league, t.division)
            as max_division_margin
    from records as r
    left join analytics.dim_teams as t on t.season = r.season and t.team_id = r.team_id
),

divisions as (
    select *, margin = max_division_margin as is_division_leader
    from standings
),

field as (
    select
        *,
        rank() over (partition by standings_date, league order by pct desc) as wild_card_rank,
        row_number() over (partition by standings_date, league order by pct desc, margin desc)
            as wild_card_place
    from divisions
    where not is_division_leader
),

co_leaders as (
    select
        standings_date, league,
        greatest(3 - sum(leaders - 1), 0)::integer as slots
    from (
        select
            standings_date, league, division,
            count(*) filter (where is_division_leader) as leaders
        from divisions
        group by standings_date, league, division
    )
    group by standings_date, league
),

cutoffs as (
    select
        f.standings_date, f.league, l.slots,
        max(f.wild_card_rank) filter (where f.wild_card_place = l.slots) as cutoff_rank,
        max(f.margin) filter (where f.wild_card_place = l.slots) as last_in_margin
    from field as f
    inner join co_leaders as l on l.standings_date = f.standings_date and l.league = f.league
    group by f.standings_date, f.league, l.slots
),

wild_card as (
    select
        f.standings_date, f.team_id, f.wild_card_rank,
        f.wild_card_rank <= c.cutoff_rank as holds_wild_card,
        if(
            f.wild_card_rank <= c.cutoff_rank,
            -(
                f.margin
                - max(f.margin) filter (where f.wild_card_rank > c.cutoff_rank)
                    over (partition by f.standings_date, f.league)
            ) / 2,
            (c.last_in_margin - f.margin) / 2
        ) as wild_card_games_behind,
        f.wild_card_rank = c.cutoff_rank
            and count(*) filter (where f.wild_card_rank <= c.cutoff_rank)
                over (partition by f.standings_date, f.league) > c.slots as wild_card_tie
    from field as f
    inner join cutoffs as c on c.standings_date = f.standings_date and c.league = f.league
)

select
    d.standings_date, d.team_id, d.team_name, d.team_code, d.league, d.division,
    d.wins, d.losses,
    d.margin as games_above_500,
    (d.max_division_margin - d.margin) / 2 as games_behind,
    d.is_division_leader,
    w.wild_card_rank,
    coalesce(w.holds_wild_card, false) as holds_wild_card,
    w.wild_card_games_behind,
    coalesce(w.wild_card_tie, false) as wild_card_tie,
    c.last_in_margin as last_spot_above_500,
    (
        select string_agg(distinct s.games_source, ' and ' order by s.games_source)
        from analytics.season_sources as s
        where s.season between year($start_date) and year($end_date)
    ) as source
from divisions as d
left join wild_card as w on w.standings_date = d.standings_date and w.team_id = d.team_id
left join cutoffs as c on c.standings_date = d.standings_date and c.league = d.league
order by d.standings_date, d.league, d.division, d.pct desc, d.wins desc, d.team_name
