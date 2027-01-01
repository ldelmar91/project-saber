-- games: each scored hitter's approach and results in one game, in the order he played them.
-- Grain and key: as game_scores, (player_id, game_id).
-- wOBA is Saber's own (context/metrics.md): sum(woba_points) / sum(woba_denominator). It counts
-- every plate appearance, including the few pitches that the approach scores leave out.
create or replace table games as
with results as (
    select
        p.batter_id as player_id,
        p.game_id,
        min(p.fielding_team_id) as opponent_id,
        sum(
            c.walk_weight * (p.walks - p.intentional_walks)
            + c.hit_by_pitch_weight * p.hit_by_pitch
            + c.single_weight * p.singles
            + c.double_weight * p.doubles
            + c.triple_weight * p.triples
            + c.home_run_weight * p.home_runs
        ) as woba_points,
        sum(p.at_bats + p.walks - p.intentional_walks + p.sacrifice_flies + p.hit_by_pitch)
            as woba_denominator
    from warehouse.analytics.fct_plays as p
    inner join warehouse.analytics.season_constants as c on c.season = p.season
    group by p.batter_id, p.game_id
),

joined as (
    select
        s.*,
        -- March has only a few games, so it counts with April.
        greatest(month(s.game_date), 4) as season_month,
        coalesce(r.woba_points, 0) as woba_points,
        coalesce(r.woba_denominator, 0) as woba_denominator,
        -- One team in one ballpark. A game ID starts with the home team.
        concat_ws(' at ', r.opponent_id, left(s.game_id, 3)) as matchup
    from game_scores as s
    left join results as r on r.player_id = s.player_id and r.game_id = s.game_id
),

compared as (
    select
        *,
        matchup is distinct from lag(matchup) over (
            partition by player_id order by game_date, game_id
        ) as starts_series
    from joined
)

select
    * exclude (matchup, starts_series),
    -- Numbers a hitter's series in order: games in a row with the same matchup.
    sum(starts_series::integer) over (
        partition by player_id order by game_date, game_id
    ) as series_number
from compared
order by player_id, game_date, game_id;
