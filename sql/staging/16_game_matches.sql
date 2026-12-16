-- staging.game_matches: every attempt to match a Retrosheet game to an MLB schedule game.
-- Grain: one row per candidate pair, plus one per game with no partner. Key: (game_id, game_pk),
-- where either can be null. For finding problems; join through staging.game_crosswalk instead.
-- Matches on date, home team and game number, which a doubleheader's two games don't share.
-- Then match_status checks the away team and final score, which played no part in the match.
-- Retrosheet numbers a single game 0 and MLB numbers it 1.
create or replace table staging.game_matches as
with pairs as (
    select
        coalesce(r.season, m.season) as season,
        r.game_id,
        m.game_pk,
        coalesce(r.game_date, m.game_date) as game_date,
        r.away_team_id = m.away_team_id
            and r.home_score = m.home_score
            and r.away_score = m.away_score as details_agree
    from staging.retrosheet_games as r
    full join staging.mlb_schedule_games as m
        on m.game_date = r.game_date
        and m.home_team_id = r.home_team_id
        and m.game_number = greatest(r.game_number, 1)
)
select
    season,
    game_id,
    game_pk,
    game_date,
    case
        when game_pk is null then 'not in MLB schedule'
        when game_id is null then 'not in Retrosheet'
        when count(*) over (partition by game_id) > 1
            or count(*) over (partition by game_pk) > 1 then 'several candidates'
        when details_agree is not true then 'away team or score differs'
        else 'matched'
    end as match_status
from pairs;
