-- metrics.team_season_line: each team's record, batting and pitching for whole seasons.
-- Grain: one row per season and team. Key: (season, team_id).
-- Params: $first_season, $last_season.
-- Source: analytics.fct_team_season_totals, which holds whichever source
-- analytics.season_sources names for each season (context/metrics.md, decision 1). Team ERA uses
-- the pitchers' earned runs, which can add up to more than the team's own (design doc section 5).
-- Rates come from summed counts, and are null when the denominator is zero.
with rates as (
    select
        *,
        hits / nullif(at_bats, 0) as batting_average,
        (hits + walks + hit_by_pitch)
            / nullif(at_bats + walks + hit_by_pitch + sacrifice_flies, 0) as on_base_percentage,
        (hits + doubles + 2 * triples + 3 * home_runs) / nullif(at_bats, 0) as slugging_percentage
    from analytics.fct_team_season_totals
    where season between $first_season and $last_season
)

select
    r.season, r.team_id, t.team_name, t.bbref_team_id as team_code, r.league, r.division,
    r.games, r.wins, r.losses,
    round(r.wins / nullif(r.wins + r.losses, 0), 3) as winning_percentage,
    r.runs, r.runs_allowed, r.runs - r.runs_allowed as run_differential,
    r.hits, r.home_runs, r.walks, r.strikeouts, r.stolen_bases,
    round(r.batting_average, 3) as batting_average,
    round(r.on_base_percentage, 3) as on_base_percentage,
    round(r.slugging_percentage, 3) as slugging_percentage,
    round(r.on_base_percentage + r.slugging_percentage, 3) as on_base_plus_slugging,
    r.outs_pitched,
    (r.outs_pitched // 3)::varchar || '.' || (r.outs_pitched % 3)::varchar as innings_pitched,
    r.hits_allowed, r.home_runs_allowed, r.walks_allowed, r.pitcher_strikeouts, r.saves,
    round(27 * r.pitcher_earned_runs / nullif(r.outs_pitched, 0), 2) as earned_run_average,
    round(3 * (r.walks_allowed + r.hits_allowed) / nullif(r.outs_pitched, 0), 2) as whip,
    r.errors,
    r.source
from rates as r
left join analytics.dim_teams as t on t.season = r.season and t.team_id = r.team_id
order by r.season, r.league, r.division, winning_percentage desc, t.team_name
