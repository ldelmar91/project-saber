-- metrics.advanced_line_by_dates: the advanced stats Saber calculates, between two dates.
-- Grain: one row per player, or per player and team when $by_team is true.
-- Params: $start_date, $end_date (inclusive); $by_team.
-- Source: the game tables (WPA: the plays), with FanGraphs' constants and park factors; earned_run_average from
-- the Retrosheet game tables. WAR keeps the season's leverage and runs per win.
-- Batting rates are null for players who didn't bat, pitching stats (fip and pitcher_*) for
-- players who didn't pitch.
-- Formulas are in context/metrics.md. wrc_plus is worked out for each team, with that team's
-- park and league, then averaged by plate appearances. A season's constants apply to every date
-- in it. Shown to: wOBA, ISO and BABIP three places, wRC+ whole, FIP and BB/K two, and BB% and
-- K% as percentages to one. WPA to two.
-- wpa is what a player did as a batter and as a runner, pitcher_wpa as a pitcher. Both are sums
-- of fct_play_wpa, so a player can have wpa with no plate appearance, such as a pinch-runner.
-- WAR, to one place, is a sum of fct_batter_war_game (batter_war) and fct_pitcher_war_game
-- (pitcher_war), which also use Savant. war is the two added before rounding, so it can differ by
-- 0.1 from the rounded parts. batter_war is null for a pitcher who never batted, ran or fielded
-- elsewhere. (Adding 0 to a rounded WAR shows -0.0 as 0.0.)
with batting_stints as (
    select
        p.season, p.player_id, p.team_id,
        min(p.game_date) as first_game,
        sum(p.plate_appearances) as plate_appearances,
        sum(p.at_bats) as at_bats,
        sum(p.hits) as hits,
        sum(p.hits - p.doubles - p.triples - p.home_runs) as singles,
        sum(p.doubles) as doubles,
        sum(p.triples) as triples,
        sum(p.home_runs) as home_runs,
        sum(p.walks) as walks,
        sum(p.intentional_walks) as intentional_walks,
        sum(p.strikeouts) as strikeouts,
        sum(p.hit_by_pitch) as hit_by_pitch,
        sum(p.sacrifice_flies) as sacrifice_flies
    from analytics.fct_batting_game as p
    where p.game_date between $start_date and $end_date
    group by p.season, p.player_id, p.team_id
    having sum(p.plate_appearances) > 0
),

pitching_stints as (
    select
        p.season, p.player_id, p.team_id,
        min(p.game_date) as first_game,
        sum(p.outs_pitched) as outs_pitched,
        sum(p.batters_faced) as plate_appearances,
        sum(p.hits_allowed) as hits,
        sum(p.home_runs_allowed) as home_runs,
        sum(p.walks_allowed) as walks,
        sum(p.pitcher_strikeouts) as strikeouts,
        sum(p.hit_batters) as hit_by_pitch
    from analytics.fct_pitching_game as p
    where p.game_date between $start_date and $end_date
    group by p.season, p.player_id, p.team_id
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
        player_id, if($by_team, team_id, null) as team_id,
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
    group by player_id, if($by_team, team_id, null)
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
        player_id, if($by_team, team_id, null) as team_id,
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
    group by player_id, if($by_team, team_id, null)
),

earned as (
    select
        g.player_id, if($by_team, g.team_id, null) as team_id, sum(g.earned_runs) as earned_runs
    from analytics.fct_pitching_game as g
    where g.game_date between $start_date and $end_date
    group by g.player_id, if($by_team, g.team_id, null)
),

batting_wpa as (
    select
        w.credited_player_id as player_id, if($by_team, w.batting_team_id, null) as team_id,
        sum(w.win_probability_added) as wpa
    from analytics.fct_play_wpa as w
    where w.game_date between $start_date and $end_date
    group by w.credited_player_id, if($by_team, w.batting_team_id, null)
),

pitching_wpa as (
    select
        w.pitcher_id as player_id, if($by_team, w.fielding_team_id, null) as team_id,
        -sum(w.win_probability_added) as pitcher_wpa
    from analytics.fct_play_wpa as w
    where w.game_date between $start_date and $end_date
    group by w.pitcher_id, if($by_team, w.fielding_team_id, null)
),

pitching_war as (
    select
        w.player_id, if($by_team, w.team_id, null) as team_id,
        sum(w.pitcher_war) as pitcher_war
    from analytics.fct_pitcher_war_game as w
    where w.game_date between $start_date and $end_date
    group by w.player_id, if($by_team, w.team_id, null)
),

batting_war as (
    select
        w.player_id, if($by_team, w.team_id, null) as team_id,
        sum(w.batter_war) as batter_war
    from analytics.fct_batter_war_game as w
    where w.game_date between $start_date and $end_date
        and (w.plate_appearances > 0 or w.batter_war <> 0)
    group by w.player_id, if($by_team, w.team_id, null)
),

fielding_stints as (
    select w.player_id, w.season, w.team_id, min(w.game_date) as first_game
    from analytics.fct_batter_war_game as w
    where w.game_date between $start_date and $end_date
        and (w.plate_appearances > 0 or w.batter_war <> 0)
    group by w.player_id, w.season, w.team_id
),

running_stints as (
    select
        w.credited_player_id as player_id, w.season, w.batting_team_id as team_id,
        min(w.game_date) as first_game
    from analytics.fct_play_wpa as w
    where w.game_date between $start_date and $end_date
    group by w.credited_player_id, w.season, w.batting_team_id
),

team_stints as (
    select s.player_id, s.season, s.team_id, min(s.first_game) as first_game
    from (
        select player_id, season, team_id, first_game from batting_stints
        union all
        select player_id, season, team_id, first_game from pitching_stints
        union all
        select player_id, season, team_id, first_game from running_stints
        union all
        select player_id, season, team_id, first_game from fielding_stints
    ) as s
    group by s.player_id, s.season, s.team_id
),

team_names as (
    select
        s.player_id, s.team_id, min(s.first_game) as first_game,
        arg_max(coalesce(t.team_name, s.team_id), s.season) as team_name,
        arg_max(coalesce(t.bbref_team_id, s.team_id), s.season) as team_code
    from team_stints as s
    left join analytics.dim_teams as t on t.season = s.season and t.team_id = s.team_id
    group by s.player_id, s.team_id
),

players as (
    select
        player_id, if($by_team, team_id, null) as team_id,
        string_agg(team_name, ', ' order by first_game) as teams,
        string_agg(team_code, ', ' order by first_game) as team_codes
    from team_names
    group by player_id, if($by_team, team_id, null)
)

select
    r.player_id, d.player_name, r.team_id, r.teams, r.team_codes,
    round(bv.batter_war, 1) + 0 as batter_war,
    round(
        if(
            bv.batter_war is null and pr.pitcher_war is null, null,
            coalesce(bv.batter_war, 0) + coalesce(pr.pitcher_war, 0)
        ), 1
    ) + 0 as war,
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
    round(27 * e.earned_runs / nullif(p.outs_pitched, 0), 2) as earned_run_average,
    b.plate_appearances, p.outs_pitched,
    (nullif(p.outs_pitched, 0) // 3)::varchar || '.' || (p.outs_pitched % 3)::varchar
        as innings_pitched,
    (
        select string_agg(distinct s.games_source, ' and ' order by s.games_source)
        from analytics.season_sources as s
        where s.season between year($start_date) and year($end_date)
    ) as source
from players as r
left join batting as b
    on b.player_id = r.player_id and b.team_id is not distinct from r.team_id
left join pitching as p
    on p.player_id = r.player_id and p.team_id is not distinct from r.team_id
left join batting_wpa as bw
    on bw.player_id = r.player_id and bw.team_id is not distinct from r.team_id
left join pitching_wpa as pw
    on pw.player_id = r.player_id and pw.team_id is not distinct from r.team_id
left join pitching_war as pr
    on pr.player_id = r.player_id and pr.team_id is not distinct from r.team_id
left join batting_war as bv
    on bv.player_id = r.player_id and bv.team_id is not distinct from r.team_id
left join earned as e
    on e.player_id = r.player_id and e.team_id is not distinct from r.team_id
left join analytics.dim_players as d on d.player_id = r.player_id
order by d.player_name, r.player_id, r.teams
