-- staging.mlb_games: one finished regular-season game from the MLB Stats API.
-- Grain: one row per game. Key: game_id, and game_pk is unique too.
-- game_id is 'mlb:' and MLB's game_pk, which never changes (docs/INGEST_DESIGN.md, rule 2).
-- expected_retrosheet_id is only a label. It is what Retrosheet should call the game: home team
-- code, start date, then 0 for a single game or 1 or 2 in a doubleheader. MLB still marks a game
-- as part of a doubleheader when the other one was postponed, and Retrosheet then numbers it 0,
-- so game_number counts the games finished. Both can change when a second game finishes.
-- game_date is the day the game started. completed_date is filled in only for suspended games.
create or replace table staging.mlb_games as
with games as (
    select
        *,
        year(official_date)::integer as season,
        if(count(*) over (partition by home_team_id, official_date) = 1, 0, game_number)
            as finished_game_number
    from raw.schedule_games
),

decisions as (
    select
        p.game_pk,
        max(l.player_id) filter (where p.wins = 1) as winning_pitcher_id,
        max(l.player_id) filter (where p.losses = 1) as losing_pitcher_id,
        max(l.player_id) filter (where p.saves = 1) as save_pitcher_id
    from raw.boxscore_pitching as p
    inner join staging.mlb_player_links as l on l.mlb_id = p.player_id
    group by p.game_pk
)

select
    g.season,
    'mlb:' || g.game_pk as game_id,
    g.game_pk,
    h.team_id || strftime(g.official_date, '%Y%m%d') || g.finished_game_number
        as expected_retrosheet_id,
    g.official_date as game_date,
    g.finished_game_number as game_number,
    'regular' as game_type,
    h.team_id as home_team_id,
    a.team_id as away_team_id,
    g.home_score,
    g.away_score,
    case when g.home_score > g.away_score then h.team_id
        when g.away_score > g.home_score then a.team_id end as winning_team_id,
    case when g.home_score > g.away_score then a.team_id
        when g.away_score > g.home_score then h.team_id end as losing_team_id,
    d.winning_pitcher_id,
    d.losing_pitcher_id,
    d.save_pitcher_id,
    g.day_night as day_or_night,
    g.scheduled_innings,
    if(g.completed_date <> g.official_date, g.completed_date, null) as completed_date,
    true as has_box_score,
    false as has_play_by_play  -- until game feeds are loaded
from games as g
left join staging.mlb_season_teams as h
    on h.season = g.season and h.mlb_team_id = g.home_team_id
left join staging.mlb_season_teams as a
    on a.season = g.season and a.mlb_team_id = g.away_team_id
left join decisions as d on d.game_pk = g.game_pk;
