-- How many career home runs does Aaron Judge have? Grain: one row.
-- Not answerable: this is what is loaded, so an offered number can be checked.
select
    min(b.season) as first_season_loaded,
    max(b.season) as last_season_loaded,
    sum(b.home_runs) as home_runs_in_loaded_seasons
from analytics.fct_batting_season_totals as b
where b.player_id = 'judga001'
