-- games: each scored hitter's approach and results in one game, in the order he played them.
-- Grain and key: as game_scores, (player_id, game_id).
-- wOBA is Saber's own (context/metrics.md): sum(woba_points) / sum(woba_denominator). It counts
-- every plate appearance, including the few pitches that the approach scores leave out.
create or replace table games as
with results as (
    select
        p.batter_id as player_id,
        p.game_id,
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
)

select
    s.*,
    -- March has only a few games, so it counts with April.
    greatest(month(s.game_date), 4) as season_month,
    coalesce(r.woba_points, 0) as woba_points,
    coalesce(r.woba_denominator, 0) as woba_denominator
from game_scores as s
left join results as r on r.player_id = s.player_id and r.game_id = s.game_id
order by s.player_id, s.game_date, s.game_id;
