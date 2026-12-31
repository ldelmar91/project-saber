-- staging.mlb_season_teams: a team's name, league and division in a season, from its box scores.
-- Grain: one row per team per season. Key: (season, team_id).
-- For a season Lahman doesn't have yet. The code comes from raw.mlb_team_codes. Everything else
-- is what the season's newest box score says. ballpark is where the team played most home games.
create or replace table staging.mlb_season_teams as
with codes as (
    select
        mlb_team_id, team_id, first_season,
        lead(first_season) over (partition by mlb_team_id order by first_season) as next_season
    from raw.mlb_team_codes
),

teams as (
    select
        year(official_date)::integer as season,
        team_id as mlb_team_id,
        max_by(team_name, (completed_date, game_pk)) as team_name,
        max_by(league_name, (completed_date, game_pk)) as league_name,
        max_by(division_name, (completed_date, game_pk)) as division_name
    from raw.boxscore_team
    group by all
),

home_parks as (
    select year(official_date)::integer as season, home_team_id, mode(venue_name) as ballpark
    from raw.schedule_games
    group by all
)

select
    t.season,
    t.mlb_team_id,
    c.team_id,
    t.team_name,
    case t.league_name when 'American League' then 'AL' when 'National League' then 'NL' end
        as league,
    replace(t.division_name, t.league_name || ' ', '') as division,
    m.franchise_id,
    h.ballpark
from teams as t
left join codes as c
    on c.mlb_team_id = t.mlb_team_id
    and t.season >= c.first_season
    and (c.next_season is null or t.season < c.next_season)
left join raw.mlb_teams as m on m.mlb_team_id = t.mlb_team_id
left join home_parks as h on h.season = t.season and h.home_team_id = t.mlb_team_id;
