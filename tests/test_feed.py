"""Tests for reading MLB game feeds, with a tiny hand-made game."""

import duckdb

from saber.ingest.feed import appearances, compare_pitches, pitches


def pitch(number, **data):
    return {"isPitch": True, "pitchNumber": number, "details": {}, "pitchData": data}


def play(index, inning, event, outs, *on, events=()):
    return {
        "result": {"eventType": event},
        "about": {"atBatIndex": index, "inning": inning, "isTopInning": True},
        "count": {"outs": outs},
        "matchup": {f"postOn{base}": {} for base in on},
        "playEvents": list(events),
    }


def test_only_pitches_are_kept_and_blanks_stay_blank():
    steal = {"isPitch": False, "details": {}}
    rows = pitches(9, [play(0, 1, "single", 0, events=(pitch(1, startSpeed=95.1), steal))])
    assert len(rows) == 1
    assert (rows[0]["at_bat_number"], rows[0]["pitch_number"]) == (1, 1)
    assert (rows[0]["pitch_speed"], rows[0]["spin_rate"]) == (95.1, None)


def test_the_situation_comes_from_the_play_before():
    rows = appearances(
        9,
        [
            play(0, 1, "double", 0, "Second"),
            play(1, 1, "strikeout", 1, "Second"),
            play(2, 1, "walk", 1, "First", "Second"),
            play(3, 2, "single", 0, "First"),  # a new inning starts empty
            play(4, 10, "field_out", 1, "Second"),  # but not always an extra one
        ],
    )
    assert [(r["outs_before"], r["bases_before"], r["bases"]) for r in rows] == [
        (0, "---", 2),
        (0, "-2-", 0),
        (1, "-2-", 0),
        (0, "---", 1),
        (0, "---", 0),
    ]
    assert [r["is_known"] for r in rows] == [True, True, True, True, False]


def test_comparing_pitches_allows_rounding_and_counts_one_sided_ones():
    events = (pitch(1, startSpeed=95.12), pitch(2, startSpeed=90.0), pitch(3))
    rows = pitches(9, [play(0, 1, "single", 0, events=events)])
    with duckdb.connect() as con:
        con.execute("create schema staging")
        columns = [name for name in rows[0] if name != "pitch_speed"]
        nulls = ", ".join(f"null::double as {name}" for name in columns[3:])
        con.execute(f"""
            create table staging.savant_pitches as
            select 'g' as game_id, 9 as game_pk, 1 as at_bat_number, n as pitch_number,
                speed as pitch_speed, {nulls}
            from (values (1, 95.1), (2, 91.0), (4, 88.0)) as t (n, speed)
        """)
        result = compare_pitches(con, rows)
    assert (result["pitches"], result["only_feed"], result["only_savant"]) == (4, 1, 1)
    assert (result["pitch_speed"], result["spin_rate"]) == (1, 0)
