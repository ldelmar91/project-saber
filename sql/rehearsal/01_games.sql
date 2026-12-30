-- rehearsal.games: one finished game as the MLB Stats API gives it, with a Retrosheet-style ID.
-- Grain: one row per game. Key: game_pk, and game_id is unique too.
-- game_id is built, not looked up, because Retrosheet publishes nothing during a season: home
-- team code, start date, then 0 for a single game or 1 or 2 in a doubleheader.
-- MLB still marks a game as part of a doubleheader when the other one was postponed. Retrosheet
-- then numbers it 0, so count the games finished, not MLB's label. The ID can therefore change
-- when a second game finishes: game_pk is the key that never changes.
-- Team codes come from the newest Lahman season, since Lahman has no row for the season itself.
-- code_changes corrects a code that changed after that season. Nothing warns about one: the old
-- code still looks valid, but no game matches Retrosheet's.
create or replace table rehearsal.games as
with code_changes (franchise_id, first_season, new_team_id) as (
    values ('OAK', 2025, 'ATH')
),

teams as (
    select m.mlb_team_id, coalesce(x.new_team_id, t.team_id) as team_id
    from raw.mlb_teams as m
    inner join staging.lahman_teams as t on t.franchise_id = m.franchise_id
    left join code_changes as x
        on x.franchise_id = m.franchise_id
        and x.first_season <= (select max(year(official_date)) from raw.schedule_games)
    where t.season = (select max(season) from staging.lahman_teams)
)
select
    h.team_id || strftime(g.official_date, '%Y%m%d')
        || if(
            count(*) over (partition by g.home_team_id, g.official_date) = 1, 0, g.game_number
        ) as game_id,
    g.game_pk,
    g.official_date as game_date,
    g.completed_date,
    h.team_id as home_team_id,
    a.team_id as away_team_id,
    g.home_score,
    g.away_score
from raw.schedule_games as g
left join teams as h on h.mlb_team_id = g.home_team_id
left join teams as a on a.mlb_team_id = g.away_team_id;
