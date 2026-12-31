-- metrics.advanced_leaders_by_dates: the top players between two dates for one calculated stat.
-- Grain: one row per player in the top $limit, plus anyone tied with the last of them.
-- Params: $start_date, $end_date (inclusive); $stat, $league and $limit as in advanced_leaders.
-- war is a player's whole value, batting plus pitching.
-- Batting stats: batter_war, woba, wrc_plus, isolated_power, babip, walk_rate, strikeout_rate,
-- walks_per_strikeout and wpa. Pitching stats: pitcher_war, fip, pitcher_babip,
-- pitcher_walk_rate, pitcher_strikeout_rate and pitcher_wpa. WAR and WPA are totals, so they
-- have no minimum.
-- fip, pitcher_babip, pitcher_walk_rate and strikeout_rate rank lowest first, the rest highest.
-- For the rest, lists only qualified players: plate_appearances >= round(3.1 * team_games) for batting,
-- outs_pitched >= 3 * team_games for pitching, where team_games is the most games any of the
-- player's counted teams played between the dates. League comes from each team's season in
-- dim_teams.
-- Source: the game tables (WPA: the plays), with FanGraphs' constants and park factors.
-- Ties at the displayed precision share a rank.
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
-- WAR keeps the season's leverage and runs per win.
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
    where $league = 'MLB' or t.league = $league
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
        player_id,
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
    group by player_id
),

fip_parts as (
    select
        s.*,
        13 * s.home_runs + 3 * (s.walks + s.hit_by_pitch) - 2 * s.strikeouts
            + c.fip_constant * s.outs_pitched / 3 as fip_points
    from pitching_stints as s
    left join analytics.season_constants as c on c.season = s.season
    left join analytics.dim_teams as t on t.season = s.season and t.team_id = s.team_id
    where $league = 'MLB' or t.league = $league
),

pitching as (
    select
        player_id,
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
    group by player_id
),

batting_wpa as (
    select w.credited_player_id as player_id, sum(w.win_probability_added) as wpa
    from analytics.fct_play_wpa as w
    left join analytics.dim_teams as t on t.season = w.season and t.team_id = w.batting_team_id
    where w.game_date between $start_date and $end_date and ($league = 'MLB' or t.league = $league)
    group by w.credited_player_id
),

pitching_wpa as (
    select w.pitcher_id as player_id, -sum(w.win_probability_added) as pitcher_wpa
    from analytics.fct_play_wpa as w
    left join analytics.dim_teams as t on t.season = w.season and t.team_id = w.fielding_team_id
    where w.game_date between $start_date and $end_date and ($league = 'MLB' or t.league = $league)
    group by w.pitcher_id
),

pitching_war as (
    select w.player_id, sum(w.pitcher_war) as pitcher_war
    from analytics.fct_pitcher_war_game as w
    left join analytics.dim_teams as t on t.season = w.season and t.team_id = w.team_id
    where w.game_date between $start_date and $end_date and ($league = 'MLB' or t.league = $league)
    group by w.player_id
),

batting_war as (
    select w.player_id, sum(w.batter_war) as batter_war
    from analytics.fct_batter_war_game as w
    left join analytics.dim_teams as t on t.season = w.season and t.team_id = w.team_id
    where w.game_date between $start_date and $end_date and ($league = 'MLB' or t.league = $league)
        and (w.plate_appearances > 0 or w.batter_war <> 0)
    group by w.player_id
),

team_games as (
    select team_id, season, count(*) as team_games
    from analytics.fct_team_game
    where game_date between $start_date and $end_date
    group by team_id, season
),

team_stints as (
    select
        g.player_id, g.team_id, g.season,
        any_value(coalesce(t.team_name, g.team_id)) as team_name,
        any_value(coalesce(t.bbref_team_id, g.team_id)) as team_code,
        any_value(tg.team_games) as team_games,
        min(g.game_date) as first_game, sum(g.earned_runs) as earned_runs
    from (
        select player_id, team_id, season, game_date, 'batter' as role, 0 as earned_runs
        from analytics.fct_batting_game
        union all
        select player_id, team_id, season, game_date, 'pitcher', earned_runs
        from analytics.fct_pitching_game
    ) as g
    inner join team_games as tg on tg.team_id = g.team_id and tg.season = g.season
    left join analytics.dim_teams as t on t.season = g.season and t.team_id = g.team_id
    where g.game_date between $start_date and $end_date
        and ($stat = 'war' or g.role = if(
            $stat in (
                'pitcher_war', 'fip', 'pitcher_babip', 'pitcher_walk_rate',
                'pitcher_strikeout_rate', 'pitcher_wpa'
            ),
            'pitcher', 'batter'
        ))
        and ($league = 'MLB' or t.league = $league)
    group by g.player_id, g.team_id, g.season
),

players as (
    select
        player_id,
        string_agg(team_name, ', ' order by first_game) as teams,
        string_agg(team_code, ', ' order by first_game) as team_codes,
        round(3.1 * max(team_games))::integer as qualifying_plate_appearances,
        3 * max(team_games) as qualifying_outs,
        sum(earned_runs) as earned_runs
    from team_stints
    group by player_id
),

stat_values as (
    select
        r.*,
        b.* exclude (player_id, first_game),
        p.* exclude (player_id, first_game),
        bw.wpa,
        pw.pitcher_wpa,
        pr.pitcher_war,
        bv.batter_war,
        if(
            bv.batter_war is null and pr.pitcher_war is null, null,
            coalesce(bv.batter_war, 0) + coalesce(pr.pitcher_war, 0)
        ) as war
    from players as r
    left join batting as b on b.player_id = r.player_id
    left join pitching as p on p.player_id = r.player_id
    left join batting_wpa as bw on bw.player_id = r.player_id
    left join pitching_wpa as pw on pw.player_id = r.player_id
    left join pitching_war as pr on pr.player_id = r.player_id
    left join batting_war as bv on bv.player_id = r.player_id
),

chosen as (
    select
        *,
        case $stat
            when 'woba' then round(woba, 3)
            when 'wrc_plus' then round(wrc_plus)
            when 'isolated_power' then round(isolated_power, 3)
            when 'babip' then round(babip, 3)
            when 'walk_rate' then round(walk_rate, 1)
            when 'strikeout_rate' then round(strikeout_rate, 1)
            when 'walks_per_strikeout' then round(walks_per_strikeout, 2)
            when 'wpa' then round(wpa, 2)
            when 'war' then round(war, 1) + 0
            when 'batter_war' then round(batter_war, 1) + 0
            when 'pitcher_war' then round(pitcher_war, 1) + 0
            when 'fip' then round(fip, 2)
            when 'pitcher_babip' then round(pitcher_babip, 3)
            when 'pitcher_walk_rate' then round(pitcher_walk_rate, 1)
            when 'pitcher_strikeout_rate' then round(pitcher_strikeout_rate, 1)
            when 'pitcher_wpa' then round(pitcher_wpa, 2)
        end::double as value,
        case
            when $stat in ('war', 'batter_war', 'pitcher_war', 'wpa', 'pitcher_wpa') then true
            when $stat in ('fip', 'pitcher_babip', 'pitcher_walk_rate', 'pitcher_strikeout_rate')
                then outs_pitched >= qualifying_outs
            else plate_appearances >= qualifying_plate_appearances
        end as is_qualified
    from stat_values
),

ranked as (
    select
        *,
        rank() over (
            order by if(
                $stat in ('fip', 'pitcher_babip', 'pitcher_walk_rate', 'strikeout_rate'),
                value, -value
            )
        ) as rank
    from chosen
    where value is not null and is_qualified
)

select
    r.rank, r.player_id, d.player_name, r.teams, r.team_codes, $stat as stat, r.value,
    round(r.batter_war, 1) + 0 as batter_war, round(r.war, 1) + 0 as war,
    round(r.woba, 3) as woba, round(r.wrc_plus)::integer as wrc_plus,
    round(r.isolated_power, 3) as isolated_power, round(r.babip, 3) as babip,
    round(r.walk_rate, 1) as walk_rate, round(r.strikeout_rate, 1) as strikeout_rate,
    round(r.walks_per_strikeout, 2) as walks_per_strikeout,
    round(r.wpa, 2) as wpa,
    round(r.pitcher_war, 1) + 0 as pitcher_war,
    round(r.fip, 2) as fip, round(r.pitcher_babip, 3) as pitcher_babip,
    round(r.pitcher_walk_rate, 1) as pitcher_walk_rate,
    round(r.pitcher_strikeout_rate, 1) as pitcher_strikeout_rate,
    round(r.pitcher_wpa, 2) as pitcher_wpa,
    if(
        $stat in (
            'pitcher_war', 'fip', 'pitcher_babip', 'pitcher_walk_rate', 'pitcher_strikeout_rate',
            'pitcher_wpa'
        ),
        round(27 * r.earned_runs / nullif(r.outs_pitched, 0), 2),
        null
    ) as earned_run_average,
    r.plate_appearances, r.qualifying_plate_appearances, r.outs_pitched, r.qualifying_outs,
    (nullif(r.outs_pitched, 0) // 3)::varchar || '.' || (r.outs_pitched % 3)::varchar
        as innings_pitched,
    (
        select string_agg(distinct s.games_source, ' and ' order by s.games_source)
        from analytics.season_sources as s
        where s.season between year($start_date) and year($end_date)
    ) as source
from ranked as r
left join analytics.dim_players as d on d.player_id = r.player_id
where r.rank <= $limit
order by r.rank, d.player_name
