-- raw.chadwick_people: one person's IDs in each source, from the Chadwick Register's 16
-- people files. Never a source of stats.
-- Grain: one row per person, including minor league, college and foreign players, managers and
-- umpires. Key: key_person. Replaced whole on every load.
-- key_retro, key_mlbam, key_fangraphs and key_bbref are unique when filled in. key_fangraphs is
-- text because FanGraphs also has IDs with letters, for minor league players.
-- Column names match the files. A blank is null.
create table if not exists raw.chadwick_people (
    key_person varchar not null, key_uuid varchar not null, key_mlbam integer, key_retro varchar,
    key_bbref varchar, key_bbref_minors varchar, key_fangraphs varchar, key_npb varchar,
    key_sr_nfl varchar, key_sr_nba varchar, key_sr_nhl varchar, key_wikidata varchar,
    name_last varchar, name_first varchar, name_given varchar, name_suffix varchar,
    name_matrilineal varchar, name_nick varchar,
    birth_year integer, birth_month integer, birth_day integer,
    death_year integer, death_month integer, death_day integer,
    pro_played_first integer, pro_played_last integer,
    mlb_played_first integer, mlb_played_last integer,
    col_played_first integer, col_played_last integer,
    pro_managed_first integer, pro_managed_last integer,
    mlb_managed_first integer, mlb_managed_last integer,
    col_managed_first integer, col_managed_last integer,
    pro_umpired_first integer, pro_umpired_last integer,
    mlb_umpired_first integer, mlb_umpired_last integer,
    _loaded_at timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (key_person)
);
