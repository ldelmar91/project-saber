-- raw.lahman_people: names, biographical facts and IDs, from People.csv.
-- Grain: one row per person, all seasons. Key: playerID. Replaced whole on every load.
-- retroID is not unique: a few people share one, so don't join on it without checking.
-- Column names match the file. A blank is null.
create table if not exists raw.lahman_people (
    ID           integer not null,
    playerID     varchar not null,
    birthYear    integer,
    birthMonth   integer,
    birthDay     integer,
    birthCity    varchar,
    birthCountry varchar,
    birthState   varchar,
    deathYear    integer,
    deathMonth   integer,
    deathDay     integer,
    deathCountry varchar,
    deathState   varchar,
    deathCity    varchar,
    nameFirst    varchar,
    nameLast     varchar,
    nameGiven    varchar,
    weight       integer,
    height       integer,
    bats         varchar,
    throws       varchar,
    debut        date,
    bbrefID      varchar,
    finalGame    date,
    retroID      varchar,
    _loaded_at timestamp not null default (now() at time zone 'utc'),  -- audit only
    primary key (playerID)
);
