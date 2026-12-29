-- metrics.advanced_leaders: the top players in one season for fWAR or one calculated stat.
-- Grain: one row per player in the top $limit, plus anyone tied with the last of them.
-- Params: $season; $stat; $league ('MLB', 'AL' or 'NL'); $limit.
-- fWAR stats: fwar (FanGraphs' batting plus its own pitching WAR) and batting_fwar. They have no
-- qualifier, and are MLB only: FanGraphs combines a traded player's teams, so the fwar columns
-- are null for one league.
-- Batting stats: woba, wrc_plus, isolated_power, babip, walk_rate, strikeout_rate,
-- walks_per_strikeout and wpa. Pitching stats: pitcher_war, fip, pitcher_babip,
-- pitcher_walk_rate, pitcher_strikeout_rate and pitcher_wpa. WAR and WPA are totals, so they
-- have no minimum.
-- fip, pitcher_babip, pitcher_walk_rate and strikeout_rate rank lowest first, the rest highest.
-- The other calculated stats list only qualified players: plate_appearances >= round(3.1 * team_games)
-- for batting, outs_pitched >= 3 * team_games for pitching. team_games is the most games any of
-- the player's counted teams played. Those counts, innings_pitched and earned_run_average come
-- from the season totals tables, which counts_source names. A league counts only what was done
-- for its teams.
-- Source: FanGraphs for fWAR; Retrosheet plays, with FanGraphs' constants and park factors, for
-- the rest: source names the calculated stats', fwar_source fWAR's. Ties at the displayed precision share a rank.
-- Formulas are in context/metrics.md. wrc_plus is worked out for each team, with that team's
-- park and league, then averaged by plate appearances. A season's constants apply to every date
-- in it. Shown to: wOBA, ISO and BABIP three places, wRC+ whole, FIP and BB/K two, and BB% and
-- K% as percentages to one. WPA to two.
-- wpa is what a player did as a batter and as a runner, pitcher_wpa as a pitcher. Both are sums
-- of fct_play_wpa, so a player can have wpa with no plate appearance, such as a pinch-runner.
-- (Adding 0 to a rounded pitcher_war shows -0.0 as 0.0.)
-- pitcher_war is a sum of fct_pitcher_war_game, a total to one place, which also uses Savant's
-- pitches (for framing and popups).
with fwar as (
    select
        coalesce(b.player_id, p.player_id) as player_id,
        b.fwar as batting_fwar,
        p.fwar as pitching_fwar
    from (select * from analytics.fct_advanced_batting_season where season = $season) as b
    full join (select * from analytics.fct_advanced_pitching_season where season = $season) as p
        on p.player_id = b.player_id
    where $league = 'MLB'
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
    where p.season = $season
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
    where p.season = $season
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
    where w.season = $season and ($league = 'MLB' or t.league = $league)
    group by w.credited_player_id
),

pitching_wpa as (
    select w.pitcher_id as player_id, -sum(w.win_probability_added) as pitcher_wpa
    from analytics.fct_play_wpa as w
    left join analytics.dim_teams as t on t.season = w.season and t.team_id = w.fielding_team_id
    where w.season = $season and ($league = 'MLB' or t.league = $league)
    group by w.pitcher_id
),

pitching_war as (
    select w.player_id, sum(w.pitcher_war) as pitcher_war
    from analytics.fct_pitcher_war_game as w
    left join analytics.dim_teams as t on t.season = w.season and t.team_id = w.team_id
    where w.season = $season and ($league = 'MLB' or t.league = $league)
    group by w.player_id
),

batting_counts as (
    select
        b.player_id, any_value(b.source) as source,
        sum(b.plate_appearances) as plate_appearances, max(tt.games) as team_games
    from analytics.fct_batting_season_totals as b
    inner join analytics.fct_team_season_totals as tt
        on tt.season = b.season and tt.team_id = b.team_id
    where b.season = $season and ($league = 'MLB' or b.league = $league)
    group by b.player_id
),

pitching_counts as (
    select
        p.player_id, any_value(p.source) as source,
        sum(p.outs_pitched) as outs_pitched, sum(p.earned_runs) as earned_runs,
        max(tt.games) as team_games
    from analytics.fct_pitching_season_totals as p
    inner join analytics.fct_team_season_totals as tt
        on tt.season = p.season and tt.team_id = p.team_id
    where p.season = $season and ($league = 'MLB' or p.league = $league)
    group by p.player_id
),

team_stints as (
    select s.player_id, s.team_id, min(s.team_order) as team_order
    from (
        select player_id, team_id, team_order, league
        from analytics.fct_batting_season_totals where season = $season
        union all
        select player_id, team_id, team_order, league
        from analytics.fct_pitching_season_totals where season = $season
    ) as s
    where $league = 'MLB' or s.league = $league
    group by s.player_id, s.team_id
),

teams as (
    select
        s.player_id,
        string_agg(coalesce(t.team_name, s.team_id), ', ' order by s.team_order) as teams,
        string_agg(coalesce(t.bbref_team_id, s.team_id), ', ' order by s.team_order) as team_codes
    from team_stints as s
    left join analytics.dim_teams as t on t.season = $season and t.team_id = s.team_id
    group by s.player_id
),

players as (
    select player_id from fwar
    union
    select player_id from batting
    union
    select player_id from pitching
    union
    select player_id from batting_wpa
),

stat_values as (
    select
        r.player_id, w.batting_fwar,
        round(
            if(
                w.batting_fwar is null and w.pitching_fwar is null,
                null,
                coalesce(w.batting_fwar, 0) + coalesce(w.pitching_fwar, 0)
            ),
            1
        ) as fwar,
        b.* exclude (player_id, first_game, plate_appearances),
        p.* exclude (player_id, first_game, outs_pitched),
        bw.wpa,
        pw.pitcher_wpa,
        pr.pitcher_war,
        bc.plate_appearances,
        round(3.1 * bc.team_games)::integer as qualifying_plate_appearances,
        pc.outs_pitched,
        pc.earned_runs,
        3 * pc.team_games as qualifying_outs,
        coalesce(bc.source, pc.source) as counts_source
    from players as r
    left join fwar as w on w.player_id = r.player_id
    left join batting as b on b.player_id = r.player_id
    left join pitching as p on p.player_id = r.player_id
    left join batting_wpa as bw on bw.player_id = r.player_id
    left join pitching_wpa as pw on pw.player_id = r.player_id
    left join pitching_war as pr on pr.player_id = r.player_id
    left join batting_counts as bc on bc.player_id = r.player_id
    left join pitching_counts as pc on pc.player_id = r.player_id
),

chosen as (
    select
        *,
        case $stat
            when 'fwar' then fwar
            when 'batting_fwar' then round(batting_fwar, 1)
            when 'pitcher_war' then round(pitcher_war, 1) + 0
            when 'woba' then round(woba, 3)
            when 'wrc_plus' then round(wrc_plus)
            when 'isolated_power' then round(isolated_power, 3)
            when 'babip' then round(babip, 3)
            when 'walk_rate' then round(walk_rate, 1)
            when 'strikeout_rate' then round(strikeout_rate, 1)
            when 'walks_per_strikeout' then round(walks_per_strikeout, 2)
            when 'wpa' then round(wpa, 2)
            when 'fip' then round(fip, 2)
            when 'pitcher_babip' then round(pitcher_babip, 3)
            when 'pitcher_walk_rate' then round(pitcher_walk_rate, 1)
            when 'pitcher_strikeout_rate' then round(pitcher_strikeout_rate, 1)
            when 'pitcher_wpa' then round(pitcher_wpa, 2)
        end::double as value,
        case
            when $stat in ('fwar', 'batting_fwar', 'pitcher_war', 'wpa', 'pitcher_wpa')
                then true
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
    r.rank, r.player_id, d.player_name, tm.teams, tm.team_codes, $stat as stat, r.value,
    round(r.batting_fwar, 1) as batting_fwar, r.fwar,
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
    round(27 * r.earned_runs / nullif(r.outs_pitched, 0), 2) as earned_run_average,
    r.plate_appearances, r.qualifying_plate_appearances, r.outs_pitched, r.qualifying_outs,
    (nullif(r.outs_pitched, 0) // 3)::varchar || '.' || (r.outs_pitched % 3)::varchar
        as innings_pitched,
    r.counts_source,
    if($league = 'MLB', 'fangraphs', null) as fwar_source,
    'retrosheet' as source
from ranked as r
left join analytics.dim_players as d on d.player_id = r.player_id
left join teams as tm on tm.player_id = r.player_id
where r.rank <= $limit
order by r.rank, d.player_name
