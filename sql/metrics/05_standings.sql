-- metrics.standings: each team's record between two dates in one season, by division, league
-- or MLB, with the wild-card race.
-- Grain: one row per team. Key: team_id.
-- Params: $start_date, $end_date (inclusive; for a full season, the season's first and last
-- game dates); $group_by ('division', 'league' or 'mlb'), which sets who games_behind is
-- measured from and the row order.
-- Source: Retrosheet's team game lines, for full seasons too (context/metrics.md, decision 1).
-- Runs scored and allowed are summed over the same games as W and L (decision 9); team_code is
-- dim_teams.bbref_team_id, shown beside team_name (decision 10).
-- games_behind is 0 for a group leader, which displays as "-". Last 10 and streak count back
-- from the team's last game in the range, ordered by date and then game number, so the second
-- game of a doubleheader comes last.
-- Wild card (decision 5): the division leaders (best W-L in the division, ties all lead) sit
-- out; the rest of each league rank by Pct with rank() and the top 3 hold a wild card, with
-- every team tied for the last spot. A tied division lead really leaves one co-leader a wild
-- card, so each extra co-leader takes one of the 3 spots. wild_card_games_behind is negative
-- for a wild-card team (games ahead of the best team without one) and positive for the others
-- (games behind the last wild-card team). tied marks a team sharing its division lead or the
-- last wild-card spot. No tiebreakers are applied.
with team_games as (
    select
        tg.season, tg.team_id, tg.wins, tg.losses, tg.runs, tg.runs_allowed,
        case when tg.wins > 0 then 'W' when tg.losses > 0 then 'L' else 'T' end as result,
        row_number() over (
            partition by tg.team_id order by tg.game_date desc, g.game_number desc
        ) as games_ago
    from analytics.fct_team_game as tg
    inner join analytics.fct_games as g on g.game_id = tg.game_id
    where tg.game_date between $start_date and $end_date
),

records as (
    select
        season, team_id,
        sum(wins) as wins, sum(losses) as losses,
        sum(runs) as runs_scored, sum(runs_allowed) as runs_allowed,
        sum(wins) filter (where games_ago <= 10) as last_10_wins,
        sum(losses) filter (where games_ago <= 10) as last_10_losses,
        any_value(result) filter (where games_ago = 1) as last_result
    from team_games
    group by season, team_id
),

streaks as (
    select
        g.team_id,
        coalesce(min(g.games_ago) filter (where g.result <> r.last_result) - 1, count(*))
            as streak_length
    from team_games as g
    inner join records as r on r.team_id = g.team_id
    group by g.team_id
),

standings as (
    select
        r.team_id, t.team_name, t.bbref_team_id as team_code, t.league, t.division,
        r.wins, r.losses, r.wins - r.losses as margin,
        r.runs_scored, r.runs_allowed,
        r.wins / nullif(r.wins + r.losses, 0) as pct,
        r.last_10_wins, r.last_10_losses,
        r.last_result || s.streak_length::varchar as streak,
        max(r.wins - r.losses) over (partition by t.league, t.division) as max_division_margin
    from records as r
    inner join streaks as s on s.team_id = r.team_id
    left join analytics.dim_teams as t on t.season = r.season and t.team_id = r.team_id
),

divisions as (
    select
        *,
        margin = max_division_margin as is_division_leader,
        count(*) filter (where margin = max_division_margin) over (partition by league, division)
            > 1 as division_tie
    from standings
),

field as (
    select
        *,
        rank() over (partition by league order by pct desc) as wild_card_rank,
        row_number() over (partition by league order by pct desc, margin desc) as wild_card_place
    from divisions
    where not is_division_leader
),

co_leaders as (
    select league, greatest(3 - coalesce(sum(leaders - 1), 0), 0)::integer as slots
    from (
        select league, division, count(*) filter (where is_division_leader) as leaders
        from divisions
        group by league, division
    )
    group by league
),

cutoffs as (
    select
        f.league, l.slots,
        max(f.wild_card_rank) filter (where f.wild_card_place = l.slots) as cutoff_rank,
        max(f.margin) filter (where f.wild_card_place = l.slots) as last_in_margin
    from field as f
    inner join co_leaders as l on l.league = f.league
    group by f.league, l.slots
),

wild_card as (
    select
        f.team_id, f.wild_card_rank,
        if(
            f.wild_card_rank <= c.cutoff_rank,
            -(
                f.margin
                - max(f.margin) filter (where f.wild_card_rank > c.cutoff_rank)
                    over (partition by f.league)
            ) / 2,
            (c.last_in_margin - f.margin) / 2
        ) as wild_card_games_behind,
        f.wild_card_rank <= c.cutoff_rank as holds_wild_card,
        f.wild_card_rank = c.cutoff_rank
            and count(*) filter (where f.wild_card_rank <= c.cutoff_rank)
                over (partition by f.league) > c.slots as wild_card_tie
    from field as f
    inner join cutoffs as c on c.league = f.league
)

select
    d.team_id, d.team_name, d.team_code, d.league, d.division,
    d.wins, d.losses,
    d.runs_scored, d.runs_allowed, d.runs_scored - d.runs_allowed as run_differential,
    round(d.pct, 3) as winning_percentage,
    (
        case $group_by
            when 'division' then max(d.margin) over (partition by d.league, d.division)
            when 'league' then max(d.margin) over (partition by d.league)
            else max(d.margin) over ()
        end - d.margin
    ) / 2 as games_behind,
    d.last_10_wins, d.last_10_losses, d.streak,
    d.is_division_leader,
    w.wild_card_rank,
    coalesce(w.holds_wild_card, false) as holds_wild_card,
    w.wild_card_games_behind,
    (d.is_division_leader and d.division_tie) or coalesce(w.wild_card_tie, false) as tied,
    (
        select string_agg(distinct s.games_source, ' and ' order by s.games_source)
        from analytics.season_sources as s
        where s.season between year($start_date) and year($end_date)
    ) as source
from divisions as d
left join wild_card as w on w.team_id = d.team_id
order by
    if($group_by = 'mlb', null, d.league),
    if($group_by = 'division', d.division, null),
    d.pct desc, d.wins desc, d.team_name
