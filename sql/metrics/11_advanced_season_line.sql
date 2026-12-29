-- metrics.advanced_season_line: fWAR and the stats Saber calculates, for whole seasons.
-- Grain: one row per season and player, or per season, player and team when $by_team is true.
-- Params: $first_season, $last_season (inclusive); $by_team.
-- Source: Retrosheet plays with FanGraphs' constants and park factors for every stat but fwar
-- and batting_fwar, which are FanGraphs' (fwar_source) until Saber's batting WAR has fielding.
-- fwar is FanGraphs' batting plus its own pitching WAR, so it is not batting_fwar plus
-- pitcher_war. FanGraphs combines a traded player's teams, so when $by_team the fwar columns
-- are filled in only for players with one team.
-- Batting rates are null for players who never batted, pitching stats (fip and pitcher_*) for
-- players who never pitched. plate_appearances, innings_pitched and earned_run_average come from
-- the season totals tables (counts_source names which), beside the stats they put in context.
-- Formulas are in context/metrics.md. wrc_plus is worked out for each team, with that team's
-- park and league, then averaged by plate appearances. A season's constants apply to every date
-- in it. Shown to: wOBA, ISO and BABIP three places, wRC+ whole, FIP and BB/K two, and BB% and
-- K% as percentages to one. WPA to two.
-- wpa is what a player did as a batter and as a runner, pitcher_wpa as a pitcher. Both are sums
-- of fct_play_wpa, so a player can have wpa with no plate appearance, such as a pinch-runner.
-- (Adding 0 to a rounded pitcher_war shows -0.0 as 0.0.)
-- pitcher_war is a sum of fct_pitcher_war_game, a total to one place, which also uses Savant's
-- pitches (for framing and popups).
with one_team_players as (
    select season, player_id, any_value(team_id) as team_id
    from (
        select season, player_id, team_id from analytics.fct_batting_season_totals
        union all
        select season, player_id, team_id from analytics.fct_pitching_season_totals
    )
    where season between $first_season and $last_season
    group by season, player_id
    having count(distinct team_id) = 1
),

fwar_seasons as (
    select
        coalesce(b.season, p.season) as season,
        coalesce(b.player_id, p.player_id) as player_id,
        b.fwar as batting_fwar,
        p.fwar as pitching_fwar
    from analytics.fct_advanced_batting_season as b
    full join analytics.fct_advanced_pitching_season as p
        on p.season = b.season and p.player_id = b.player_id
    where coalesce(b.season, p.season) between $first_season and $last_season
),

fwar as (
    select f.*, if($by_team, o.team_id, null) as team_id
    from fwar_seasons as f
    left join one_team_players as o on o.season = f.season and o.player_id = f.player_id
    where not $by_team or o.team_id is not null
),

batting_stints as (
    select
        p.season, p.batter_id as player_id, p.batting_team_id as team_id,
        min(p.game_date) as first_game,
        sum(p.plate_appearances) as plate_appearances,
        sum(p.at_bats) as at_bats,
        sum(p.hits) as hits,
        sum(p.singles) as singles,
        sum(p.doubles) as doubles,
        sum(p.triples) as triples,
        sum(p.home_runs) as home_runs,
        sum(p.walks) as walks,
        sum(p.intentional_walks) as intentional_walks,
        sum(p.strikeouts) as strikeouts,
        sum(p.hit_by_pitch) as hit_by_pitch,
        sum(p.sacrifice_flies) as sacrifice_flies
    from analytics.fct_plays as p
    where p.season between $first_season and $last_season
    group by p.season, p.batter_id, p.batting_team_id
    having sum(p.plate_appearances) > 0
),

pitching_stints as (
    select
        p.season, p.pitcher_id as player_id, p.fielding_team_id as team_id,
        min(p.game_date) as first_game,
        sum(p.outs_after - p.outs_before) as outs_pitched,
        sum(p.plate_appearances) as plate_appearances,
        sum(p.at_bats) as at_bats,
        sum(p.hits) as hits,
        sum(p.home_runs) as home_runs,
        sum(p.walks) as walks,
        sum(p.strikeouts) as strikeouts,
        sum(p.hit_by_pitch) as hit_by_pitch
    from analytics.fct_plays as p
    where p.season between $first_season and $last_season
    group by p.season, p.pitcher_id, p.fielding_team_id
),

woba_parts as (
    select
        s.*,
        c.walk_weight * (s.walks - s.intentional_walks) + c.hit_by_pitch_weight * s.hit_by_pitch
            + c.single_weight * s.singles + c.double_weight * s.doubles
            + c.triple_weight * s.triples + c.home_run_weight * s.home_runs as woba_points,
        s.at_bats + s.walks - s.intentional_walks + s.sacrifice_flies + s.hit_by_pitch
            as woba_denominator,
        c.league_woba, c.woba_scale, c.runs_per_plate_appearance,
        f.park_factor, b.wrc_per_plate_appearance
    from batting_stints as s
    left join analytics.season_constants as c on c.season = s.season
    left join analytics.dim_teams as t on t.season = s.season and t.team_id = s.team_id
    left join analytics.park_factors as f on f.season = s.season and f.team_id = s.team_id
    left join analytics.league_baselines as b on b.season = s.season and b.league = t.league
),

wrc_parts as (
    select
        *,
        100 * (
            (woba_points / nullif(woba_denominator, 0) - league_woba) / woba_scale
            + runs_per_plate_appearance * (2 - park_factor)
        ) / wrc_per_plate_appearance as stint_wrc_plus
    from woba_parts
),

batting as (
    select
        season, player_id, if($by_team, team_id, null) as team_id,
        min(first_game) as first_game,
        sum(plate_appearances) as plate_appearances,
        sum(woba_points) / nullif(sum(woba_denominator), 0) as woba,
        sum(plate_appearances * stint_wrc_plus)
            / sum(plate_appearances) filter (where stint_wrc_plus is not null) as wrc_plus,
        (sum(doubles) + 2 * sum(triples) + 3 * sum(home_runs)) / nullif(sum(at_bats), 0)
            as isolated_power,
        (sum(hits) - sum(home_runs)) / nullif(
            sum(at_bats) - sum(strikeouts) - sum(home_runs) + sum(sacrifice_flies), 0
        ) as babip,
        100 * sum(walks) / sum(plate_appearances) as walk_rate,
        100 * sum(strikeouts) / sum(plate_appearances) as strikeout_rate,
        sum(walks) / nullif(sum(strikeouts), 0) as walks_per_strikeout
    from wrc_parts
    group by season, player_id, if($by_team, team_id, null)
),

fip_parts as (
    select
        s.*,
        13 * s.home_runs + 3 * (s.walks + s.hit_by_pitch) - 2 * s.strikeouts
            + c.fip_constant * s.outs_pitched / 3 as fip_points
    from pitching_stints as s
    left join analytics.season_constants as c on c.season = s.season
),

pitching as (
    select
        season, player_id, if($by_team, team_id, null) as team_id,
        min(first_game) as first_game,
        sum(outs_pitched) as outs_pitched,
        3 * sum(fip_points) / nullif(sum(outs_pitched), 0) as fip,
        (sum(hits) - sum(home_runs)) / nullif(
            sum(plate_appearances) - sum(walks) - sum(hit_by_pitch) - sum(strikeouts)
                - sum(home_runs), 0
        ) as pitcher_babip,
        100 * sum(walks) / nullif(sum(plate_appearances), 0) as pitcher_walk_rate,
        100 * sum(strikeouts) / nullif(sum(plate_appearances), 0) as pitcher_strikeout_rate
    from fip_parts
    group by season, player_id, if($by_team, team_id, null)
),

batting_wpa as (
    select
        w.season, w.credited_player_id as player_id, if($by_team, w.batting_team_id, null) as team_id,
        sum(w.win_probability_added) as wpa
    from analytics.fct_play_wpa as w
    where w.season between $first_season and $last_season
    group by w.season, w.credited_player_id, if($by_team, w.batting_team_id, null)
),

pitching_wpa as (
    select
        w.season, w.pitcher_id as player_id, if($by_team, w.fielding_team_id, null) as team_id,
        -sum(w.win_probability_added) as pitcher_wpa
    from analytics.fct_play_wpa as w
    where w.season between $first_season and $last_season
    group by w.season, w.pitcher_id, if($by_team, w.fielding_team_id, null)
),

pitching_war as (
    select
        w.season, w.player_id, if($by_team, w.team_id, null) as team_id,
        sum(w.pitcher_war) as pitcher_war
    from analytics.fct_pitcher_war_game as w
    where w.season between $first_season and $last_season
    group by w.season, w.player_id, if($by_team, w.team_id, null)
),

players as (
    select season, player_id, team_id from fwar
    union
    select season, player_id, team_id from batting_wpa
    union
    select season, player_id, team_id from batting
    union
    select season, player_id, team_id from pitching
),

stints as (
    select
        season, player_id, team_id, team_order, source, plate_appearances, 0 as outs_pitched,
        0 as earned_runs
    from analytics.fct_batting_season_totals
    where season between $first_season and $last_season
    union all
    select season, player_id, team_id, team_order, source, 0, outs_pitched, earned_runs
    from analytics.fct_pitching_season_totals
    where season between $first_season and $last_season
),

team_stints as (
    select
        s.season, s.player_id, s.team_id, min(s.team_order) as team_order,
        any_value(s.source) as source,
        sum(s.plate_appearances) as plate_appearances, sum(s.outs_pitched) as outs_pitched,
        sum(s.earned_runs) as earned_runs,
        any_value(t.team_name) as team_name, any_value(t.bbref_team_id) as team_code
    from stints as s
    left join analytics.dim_teams as t on t.season = s.season and t.team_id = s.team_id
    group by s.season, s.player_id, s.team_id
),

counts as (
    select
        season, player_id, if($by_team, team_id, null) as team_id,
        any_value(source) as counts_source,
        string_agg(coalesce(team_name, team_id), ', ' order by team_order) as teams,
        string_agg(coalesce(team_code, team_id), ', ' order by team_order) as team_codes,
        sum(plate_appearances) as plate_appearances, sum(outs_pitched) as outs_pitched,
        sum(earned_runs) as earned_runs
    from team_stints
    group by season, player_id, if($by_team, team_id, null)
)

select
    r.season, r.player_id, d.player_name, r.team_id, c.teams, c.team_codes,
    round(w.batting_fwar, 1) as batting_fwar,
    round(
        if(
            w.batting_fwar is null and w.pitching_fwar is null,
            null,
            coalesce(w.batting_fwar, 0) + coalesce(w.pitching_fwar, 0)
        ),
        1
    ) as fwar,
    round(b.woba, 3) as woba, round(b.wrc_plus)::integer as wrc_plus,
    round(b.isolated_power, 3) as isolated_power, round(b.babip, 3) as babip,
    round(b.walk_rate, 1) as walk_rate, round(b.strikeout_rate, 1) as strikeout_rate,
    round(b.walks_per_strikeout, 2) as walks_per_strikeout,
    round(bw.wpa, 2) as wpa,
    round(pr.pitcher_war, 1) + 0 as pitcher_war,
    round(p.fip, 2) as fip, round(p.pitcher_babip, 3) as pitcher_babip,
    round(p.pitcher_walk_rate, 1) as pitcher_walk_rate,
    round(p.pitcher_strikeout_rate, 1) as pitcher_strikeout_rate,
    round(pw.pitcher_wpa, 2) as pitcher_wpa,
    round(27 * c.earned_runs / nullif(c.outs_pitched, 0), 2) as earned_run_average,
    c.plate_appearances, c.outs_pitched,
    (nullif(c.outs_pitched, 0) // 3)::varchar || '.' || (c.outs_pitched % 3)::varchar
        as innings_pitched,
    c.counts_source,
    'fangraphs' as fwar_source,
    'retrosheet' as source
from players as r
left join fwar as w
    on w.season = r.season and w.player_id = r.player_id
    and w.team_id is not distinct from r.team_id
left join batting as b
    on b.season = r.season and b.player_id = r.player_id
    and b.team_id is not distinct from r.team_id
left join pitching as p
    on p.season = r.season and p.player_id = r.player_id
    and p.team_id is not distinct from r.team_id
left join batting_wpa as bw
    on bw.season = r.season and bw.player_id = r.player_id
    and bw.team_id is not distinct from r.team_id
left join pitching_wpa as pw
    on pw.season = r.season and pw.player_id = r.player_id
    and pw.team_id is not distinct from r.team_id
left join pitching_war as pr
    on pr.season = r.season and pr.player_id = r.player_id
    and pr.team_id is not distinct from r.team_id
left join counts as c
    on c.season = r.season and c.player_id = r.player_id
    and c.team_id is not distinct from r.team_id
left join analytics.dim_players as d on d.player_id = r.player_id
order by r.season, d.player_name, r.player_id, c.teams
