"""The Streamlit dashboard: standings, leaderboards, teams, player cards and the Ask chat.

Run it with `uv run saber dashboard`. This file only draws widgets; saber.app.views decides
which saber.metrics function to call, and every number comes from one. The Ask tab hands
questions to saber.agent.loop.Agent; saber.app.chat formats its steps.
"""

from __future__ import annotations

from functools import partial
from typing import Any, Literal

import duckdb
import streamlit as st

from saber.app import reload

# Before the other saber imports: a running server must not mix old and new saber modules.
CODE_VERSION = reload.forget_changed_modules()

from saber.agent.loop import Agent, describe_api_error  # noqa: E402
from saber.app import chat, views  # noqa: E402
from saber.app import history as history_files  # noqa: E402
from saber.app.views import CATEGORIES, PERIOD_KINDS, SIDES, Period  # noqa: E402
from saber.config import get_settings  # noqa: E402
from saber.metrics import LEAGUES, Rows  # noqa: E402

reload.stamp_modules(CODE_VERSION)
DB_PATH = get_settings().db_path
WIDE_COLUMNS = {"player_name", "team_name"}
NARROW_WIDTHS = {"team_name": 136, "status": 78, "*": 42}  # pixels, for two tables side by side
PINNED_COLUMNS = {"rank", "player_name", "team_name"}  # stay in view on a narrow screen


def db_version() -> float:
    """The database file's modified time, so cached results refresh after a load."""
    return DB_PATH.stat().st_mtime if DB_PATH.exists() else 0.0


@st.cache_data(show_spinner=False)
def _run(view: str, versions: tuple[float, float], **kwargs: Any) -> Any:
    with views.connect_read_only(DB_PATH) as con:
        return getattr(views, view)(con, **kwargs)


def run(view: str, **kwargs: Any) -> Any:
    """Call a saber.app.views function on a short read-only connection; stop the page on errors.

    Results are cached until the database or the saber code changes.
    """
    try:
        return _run(view, (db_version(), CODE_VERSION), **kwargs)
    except FileNotFoundError as exc:
        st.error(str(exc))
    except duckdb.IOException as exc:
        st.error(f"Can't open the database; is `saber load` running? {exc}")
    except ValueError as exc:
        st.error(str(exc))
    st.stop()


def show_table(
    rows: Rows,
    layout: tuple[str, ...],
    stat: str | None = None,
    *,
    hide: tuple[str, ...] = (),
    note: str = "",
    headers: dict[str, str] | None = None,
    explained: bool = False,
    key: str | None = None,
    opens: str | None = None,
    came_from: tuple[str, str] | None = None,
    footer: bool = True,
    narrow: bool = False,
    height: int | Literal["content"] = "content",
) -> None:
    """A table sized to its rows, in its layout's order, then a caption naming its source.

    Every header has a tooltip; with `explained`, a "What do these columns mean?" button sits
    beside the source line under the table, listing only the columns shown.
    With a `key` and `opens` ("player" or "team"), ticking a row opens that player's card
    (with `came_from` for its Back button) or that team's page. A player table also gets an
    "Open a player's card" picker under it, which works from the keyboard. `footer=False`
    leaves the source line to the caller, for a grid of small tables. `narrow` sets tight
    column widths, for two tables side by side. A `height` in pixels makes a long table scroll
    inside, with its headers in view.
    """
    if not rows:
        st.info("No rows for this choice.")
        return
    shown = views.columns(rows, layout, stat, hide, headers=headers)
    config = {}
    for column in shown:
        width: Any = "medium" if column.name in WIDE_COLUMNS else None
        if narrow:
            width = NARROW_WIDTHS.get(column.name, NARROW_WIDTHS["*"])
        pinned = True if column.name in PINNED_COLUMNS else None
        header = column.header or " "
        help_text = views.column_help(column.name)
        if column.is_text:
            config[column.name] = st.column_config.TextColumn(
                header, alignment="right", width=width, pinned=pinned, help=help_text
            )
        elif column.number_format:
            config[column.name] = st.column_config.NumberColumn(
                header,
                format=column.number_format,
                width=width,
                pinned=pinned,
                help=help_text,
            )
        else:
            config[column.name] = st.column_config.Column(
                header, width=width, pinned=pinned, help=help_text
            )
    id_column = f"{opens}_id"
    clickable = key is not None and opens is not None and id_column in rows[0]
    ids = [row[id_column] for row in rows] if clickable else []
    labels = [row.get(f"{opens}_name") or row.get(id_column) for row in rows] if clickable else []
    st.dataframe(
        views.display_rows(rows, shown),
        column_order=[column.name for column in shown],
        column_config=config,
        hide_index=True,
        height=height,
        placeholder="",
        key=key,
        on_select=partial(_open_row, key, opens, ids, labels, came_from) if clickable else "ignore",
        selection_mode="single-row",
    )
    names = tuple(column.name for column in shown)
    if clickable and opens == "player":
        note = views.join_caption(note, TICK_NOTE)
    if footer:
        text = views.join_caption(views.caption(rows, names), note)
        table_footer(text, names if explained else ())
    if clickable and opens == "player":
        _player_picker(f"{key}|picker", rows, came_from)


TICK_NOTE = "Tick the box at the left of a row to open that player's card"


def table_footer(text: str, explained: tuple[str, ...] | list[str] = ()) -> None:
    """Under a table: its source line, then "What do these columns mean?" for `explained`.

    The same place on every view, so the help is always next to what it explains.
    """
    footer = st.container(horizontal=True, vertical_alignment="center", gap="medium")
    footer.caption(text, width="stretch")
    if explained:
        explain(list(explained), footer)


def _open_row(
    key: str, opens: str, ids: list[str], names: list[str], came_from: tuple[str, str] | None
) -> None:
    """Open the ticked row's player card or team (a table callback)."""
    state = st.session_state
    if (row := views.picked_row(state, key)) is None:
        return
    if opens == "team":
        views.show_team(state, ids[row])
    else:
        _show_player(ids[row], names[row], came_from)


def _player_picker(key: str, rows: Rows, came_from: tuple[str, str] | None) -> None:
    """An "Open a player's card" box listing the table's players, in the table's order."""
    names = {row["player_id"]: row.get("player_name") or row["player_id"] for row in rows}
    st.selectbox(
        "Open a player's card",
        list(names),
        index=None,
        format_func=names.get,
        placeholder="Pick a player from this table",
        key=key,
        on_change=_pick_player,
        args=(key, names, came_from),
        filter_mode="contains",
    )


def _pick_player(key: str, names: dict[str, str], came_from: tuple[str, str] | None) -> None:
    """Open the picked player's card, and empty the box for next time (a widget callback)."""
    state = st.session_state
    if player_id := state[key]:
        state[key] = None
        _show_player(player_id, names.get(player_id, player_id), came_from)


def _show_player(player_id: str, name: str, came_from: tuple[str, str] | None) -> None:
    """Open a player's card, with a note while the Players tab draws it."""
    views.show_player(st.session_state, player_id, came_from)
    st.toast(f"Opening {name}'s card...")


# ---- The period bar -----------------------------------------------------------------------


def _sync_dates(source: str) -> None:
    """Keep the date sliders and date boxes showing the same dates (a widget callback).

    A date picked by hand no longer matches the Quick period, so that box is emptied.
    """
    state = st.session_state
    state.quick_period = None
    if source == "as_of_slider":
        state.as_of = state.as_of_box = state.as_of_slider
    elif source == "as_of_box":
        if state.as_of_box:
            state.as_of = state.as_of_slider = state.as_of_box
    elif source == "range_slider":
        state.date_range = state.range_slider
        state.start_box, state.end_box = state.date_range
    else:
        start = state.start_box or state.date_range[0]
        end = state.end_box or state.date_range[1]
        if start > end:  # moving one end past the other moves both
            start, end = (start, start) if source == "start_box" else (end, end)
        state.date_range = state.range_slider = (start, end)
        state.start_box, state.end_box = start, end


def _remember_dates(season: int, first: Any, last: Any) -> None:
    """Start each season at its full range, and give the date widgets their remembered values."""
    state = st.session_state
    if state.get("dates_season") != season:
        state.dates_season = season
        state.as_of = last
        state.date_range = (first, last)
        for key in ("as_of_slider", "as_of_box", "range_slider", "start_box", "end_box"):
            state.pop(key, None)
        state.quick_period = None
    state.setdefault("as_of_slider", state.as_of)
    state.setdefault("as_of_box", state.as_of)
    state.setdefault("range_slider", state.date_range)
    state.setdefault("start_box", state.date_range[0])
    state.setdefault("end_box", state.date_range[1])


def _use_quick_period(choices: dict[str, tuple[Any, Any]]) -> None:
    """Fill the date range from the Quick period box and switch to it (a widget callback)."""
    state = st.session_state
    if (label := state.quick_period) in choices:
        state.period_kind = "Date range"
        state.date_range = state.range_slider = choices[label]
        state.start_box, state.end_box = choices[label]


def _clear_quick_period() -> None:
    """Another Period choice no longer matches the Quick period (a widget callback)."""
    st.session_state.quick_period = None


def _use_whole_season() -> None:
    """Go back to the whole season (a button callback). The dates picked are kept for later."""
    st.session_state.period_kind = PERIOD_KINDS[0]
    _clear_quick_period()


def bar_label(seasons: list[int]) -> str:
    """The period bar's label when folded: the period the choices in it make, then "change".

    Read from the session state, since the label is drawn before the widgets inside it.
    """
    state = st.session_state
    season = state.get("season")
    season = season if season in seasons else seasons[0]
    kind = state.get("period_kind") or PERIOD_KINDS[0]
    first, last = run("season_dates", season=season)
    start, end, as_of = first, last, last
    if state.get("dates_season") == season:
        (start, end), as_of = state.date_range, state.as_of
    period = views.make_period(
        kind, season, first, last, start, as_of if kind != "Date range" else end
    )
    return f"{period.describe()} · change the season or dates"


def choose_period() -> Period:
    """The period bar: a loaded season (latest by default), then the whole season, the season
    through a date, or a date range. Dates are picked with a slider or typed in boxes, kept in
    sync, and a range is always complete, so the page never waits on half a choice. Beside it,
    "Back to whole season" shows for any other period."""
    seasons = run("seasons")
    # Two columns even without the button: a bar that moved would be redrawn, and fold. On a phone
    # they stack, so the button never squeezes the bar.
    bar_column, button_column = st.columns([4, 1])
    bar = bar_column.expander(bar_label(seasons), expanded=False, key="period_bar")
    season_column, kind_column, quick_column = bar.columns([1, 2, 1])
    season = season_column.selectbox("Season", seasons, key="season", persist_state="page")
    first, last = run("season_dates", season=season)
    _remember_dates(season, first, last)
    quick = views.quick_periods(first, last, run("all_star_break", season=season))
    quick_column.selectbox(
        "Quick period",
        list(quick),
        index=None,
        placeholder="Pick one",
        key="quick_period",
        persist_state="page",
        on_change=_use_quick_period,
        args=(quick,),
        help="Sets the date range. The halves split at the All-Star break in the schedule; "
        "recent days count back from the last game loaded.",
    )
    kind = kind_column.radio(
        "Period",
        PERIOD_KINDS,
        horizontal=True,
        key="period_kind",
        persist_state="page",
        on_change=_clear_quick_period,
    )
    limits = {"min_value": first, "max_value": last}
    state = st.session_state
    if kind == "Season as of":
        slider_column, box_column = bar.columns([3, 1])
        slider_column.slider(
            "Through",
            **limits,
            format="MMM D",
            key="as_of_slider",
            persist_state="page",
            on_change=_sync_dates,
            args=("as_of_slider",),
        )
        box_column.date_input(
            "Through",
            **limits,
            format="MM/DD/YYYY",
            key="as_of_box",
            persist_state="page",
            on_change=_sync_dates,
            args=("as_of_box",),
        )
    elif kind == "Date range":
        slider_column, start_column, end_column = bar.columns([2, 1, 1])
        slider_column.slider(
            "Dates",
            **limits,
            format="MMM D",
            key="range_slider",
            persist_state="page",
            on_change=_sync_dates,
            args=("range_slider",),
        )
        start_column.date_input(
            "From",
            **limits,
            format="MM/DD/YYYY",
            key="start_box",
            persist_state="page",
            on_change=_sync_dates,
            args=("start_box",),
        )
        end_column.date_input(
            "To",
            **limits,
            format="MM/DD/YYYY",
            key="end_box",
            persist_state="page",
            on_change=_sync_dates,
            args=("end_box",),
        )
    if kind != "Whole season":
        bar.caption(views.date_note(first, last))
        button_column.button(
            "Back to whole season", key="whole_season", on_click=_use_whole_season, width="stretch"
        )
    start, end = state.date_range
    return views.make_period(
        kind, season, first, last, start, state.as_of if kind == "Season as of" else end
    )


# ---- Tabs ---------------------------------------------------------------------------------


TIE_RULE = "Ties are shown as ties; MLB's tiebreakers are not applied."


# Two tables side by side have room for the race columns only; MLB shows everything.
TWO_UP_HIDE = ("runs_scored", "runs_allowed", "run_differential", "streak")
MORE_ON_MLB = "The MLB tab has every column"
MLB_HEIGHT = 600  # pixels: 30 teams scroll inside, so the column names stay in view


def standings_tab(period: Period) -> None:
    """Division, League and MLB standings; picking a team or ticking its row opens it on Teams."""
    state = st.session_state
    race = period.is_race
    rows = views.add_standings_columns(run("standings", period=period, group_by="division"))
    # Always drawn, even empty: a note that moved the tabs down would reset them to Division.
    note = st.container()
    if not race:
        note.info(f"Records for {period.describe()} only, not the season standings.")
    elif early := views.early_season(rows):
        note.info(early)
    team_picker(rows)
    daily = run("standings_by_date", period=period) if race else []
    no_chart = views.no_season_chart(period, daily)
    division, league, mlb = st.tabs(["Division", "League", "MLB"])
    with division:
        notes = views.tie_notes(rows) if race else []
        hide = ("league", "division", "status", "wild_card_games_behind", *TWO_UP_HIDE)
        if no_chart:
            st.caption(no_chart)
        for table, chart, name, group in division_places(rows, charts=not no_chart):
            with table:
                st.markdown(f"**{name}**")
                standings_table(group, hide, state, name, period)
            if chart:
                with chart:
                    season_chart(name, views.same_division(daily, group[0]))
        if not no_chart:
            st.caption(views.CHART_NOTE)
        above = () if no_chart else ("games_above_500",)
        standings_footer(rows, hide, *notes, TIE_RULE if notes else "", explained=above)
    with league:
        rows = views.add_standings_columns(run("standings", period=period, group_by="league"))
        notes = []
        if race:
            hide = ("league", "division", "games_behind", "last_10", *TWO_UP_HIDE)
        else:
            hide = ("league", "division", "status", "wild_card_games_behind", "last_10")
            hide += TWO_UP_HIDE
        if no_chart:
            st.caption(no_chart)
        for table, chart, league_name, group in league_places(rows, charts=not no_chart):
            with table:
                if no_chart:
                    st.markdown(f"**{league_name}**")
                if not race:
                    standings_table(group, hide, state, league_name, period)
                    continue
                notes += views.tie_notes(group)
                for title, part in views.wild_card_groups(group):
                    st.caption(title)
                    standings_table(part, hide, state, league_name, title, period)
                    if title == "Division leaders" and (taken := views.wild_cards_taken(group)):
                        st.caption(taken)  # where the wild-card table would be
            if chart:
                with chart:
                    wild_card_chart(league_name, [r for r in daily if r["league"] == league_name])
        if not no_chart:
            st.caption(views.RACE_NOTE)
        above = () if no_chart else ("games_above_500",)
        standings_footer(rows, hide, *notes, TIE_RULE if race else "", explained=above)
    with mlb:
        rows = views.add_standings_columns(run("standings", period=period, group_by="mlb"))
        show_table(
            rows,
            views.STANDINGS_LAYOUT,
            hide=("division", "status", "wild_card_games_behind"),
            headers=views.STANDINGS_HEADERS,
            explained=True,
            key=views.table_key(state, "standings", "MLB", period),
            opens="team",
            height=MLB_HEIGHT,
        )


LEAGUE_NAMES = {"AL": "American League", "NL": "National League"}


def division_places(rows: Rows, charts: bool) -> list[tuple[Any, Any, str, Rows]]:
    """(table's place, chart's place, "AL East", its rows) for each division.

    With charts, each division has its own row: the table, and its season chart to the right (or
    under it on a phone). A line separates the rows, and a heading starts each league. Without,
    the tables sit two across, AL on the left and NL on the right.
    """
    leagues = {} if charts else dict(zip(("AL", "NL"), st.columns(2), strict=True))
    places = []
    for league in ("AL", "NL"):
        for division in ("East", "Central", "West"):
            group = [r for r in rows if (r["league"], r["division"]) == (league, division)]
            if group:
                if charts:
                    if places:
                        st.divider()
                    if not any(name.startswith(league) for _, _, name, _ in places):
                        st.markdown(f"#### {LEAGUE_NAMES[league]}")
                table, chart = st.columns(2, gap="medium") if charts else (leagues[league], None)
                places.append((table, chart, f"{league} {division}", group))
    return places


def league_places(rows: Rows, charts: bool) -> list[tuple[Any, Any, str, Rows]]:
    """(tables' place, chart's place, "AL", its rows) for each league.

    With charts, each league has its own row, as each division does in division_places: its
    tables, and its wild-card chart to the right. Without, the leagues sit side by side.
    """
    columns = [] if charts else st.columns(2)
    places = []
    for n, league in enumerate(("AL", "NL")):
        group = [r for r in rows if r["league"] == league]
        if not group:
            continue
        if not charts:
            places.append((columns[n], None, league, group))
            continue
        if places:
            st.divider()
        st.markdown(f"#### {LEAGUE_NAMES[league]}")
        places.append((*st.columns(2), league, group))
    return places


def season_chart(name: str, rows: Rows) -> None:
    """One division's race, day by day, and a sentence saying where it stands."""
    draw_chart(name, views.season_chart(rows), views.race_sentence(rows))


def wild_card_chart(league: str, rows: Rows) -> None:
    """One league's wild-card race, day by day, who holds the last spot, and who isn't shown."""
    spec = views.wild_card_chart(rows)
    draw_chart(f"{league} wild-card", spec, views.wild_card_sentence(rows))
    st.caption(views.leaders_not_shown(rows))


def draw_chart(name: str, spec: dict[str, Any], sentence: str) -> None:
    """A season chart with its sentence under it, which screen readers also get."""
    st.vega_lite_chart(
        spec=spec,
        width="stretch",
        key=f"season_chart|{name}",
        alt=f"{name} season chart. {sentence}",
    )
    st.caption(sentence)


def team_picker(rows: Rows) -> None:
    """An "Open a team's page" box above the standings, which works from the keyboard."""
    names = dict(views.teams(rows))
    box, note = st.columns(2, vertical_alignment="bottom")
    box.selectbox(
        "Open a team's page",
        list(names),
        index=None,
        format_func=names.get,
        placeholder="Pick a team",
        key="standings_team",
        on_change=_pick_team,
        filter_mode="contains",
    )
    note.caption("Or tick the box at the left of a team's row.")


def _pick_team() -> None:
    """Open the picked team's page, and empty the box for next time (a widget callback)."""
    state = st.session_state
    if team_id := state.standings_team:
        state.standings_team = None
        views.show_team(state, team_id)


def standings_table(rows: Rows, hide: tuple[str, ...], state: Any, *key_parts: Any) -> None:
    """One small standings table in a grid; the grid's footer says the source."""
    show_table(
        rows,
        views.STANDINGS_LAYOUT,
        headers=views.STANDINGS_HEADERS,
        hide=hide,
        key=views.table_key(state, "standings", *key_parts),
        opens="team",
        footer=False,
        narrow=True,
    )


def standings_footer(
    rows: Rows, hide: tuple[str, ...], *notes: str, explained: tuple[str, ...] = ()
) -> None:
    """Under a grid of standings tables: source, notes and what the columns mean.

    `explained` adds stats shown outside the tables, such as the season chart's.
    """
    shown = [c.name for c in views.columns(rows, views.STANDINGS_LAYOUT, hide=hide)]
    text = views.join_caption(views.caption(rows), *notes, MORE_ON_MLB)
    table_footer(text, [*shown, *explained])


CATEGORY_CAPTIONS = (
    "Box-score counts",
    "Overall value and rates, such as WAR and wRC+",
    "Ball tracking: how hard it was hit",
)


def side_and_category(prefix: str, sides: tuple[str, ...] = SIDES) -> tuple[str, str]:
    """Batting or Pitching, then Standard, Advanced or Statcast, as two rows of buttons."""
    left, right = st.columns([1, 2])
    side = sides[0]
    if len(sides) > 1:
        side = left.radio(
            "Stats", sides, horizontal=True, key=f"{prefix}_side", persist_state="page"
        )
    category = right.radio(
        "Type",
        CATEGORIES,
        captions=CATEGORY_CAPTIONS,
        horizontal=True,
        key=f"{prefix}_category",
        persist_state="page",
    )
    return side, category


def leaders_tab(period: Period) -> None:
    side, category = side_and_category("leaders")
    stat_column, league_column, top_column = st.columns([2, 1, 1])
    stat = stat_column.selectbox(
        "Stat",
        views.LEADER_STATS[side, category],
        format_func=views.stat_label,
        key=f"leaders_stat_{side}_{category}",
        persist_state="page",
    )
    league = league_column.selectbox("League", LEAGUES, key="leaders_league", persist_state="page")
    limit = top_column.selectbox(
        "Top", views.TOP_CHOICES, index=1, key="leaders_top", persist_state="page"
    )
    st.markdown(f"**{views.describe_leaders(side, category, stat, league, period)}**")
    rows = run(
        "leaders",
        side=side,
        category=category,
        period=period,
        stat=stat,
        league=league,
        limit=int(limit),
    )
    if line := views.qualifier_line(rows, run("team_qualifiers", period=period)):
        st.caption(line)
    role = views.ROLE_OF_SIDE[side] if category == "Statcast" else None
    note = "Ranked lowest first: lower is better." if views.lower_is_better(stat, role) else ""
    show_table(
        rows,
        views.LAYOUTS["leaders", side, category],
        stat,
        note=note,
        explained=True,
        key=views.table_key(
            st.session_state, "leaders_table", side, category, stat, league, limit, period
        ),
        opens="player",
        came_from=("Leaders", "Leaders"),
    )


def teams_tab(period: Period) -> None:
    standings = run("standings", period=period)
    choices = dict(views.teams(standings))
    team_id = st.selectbox(
        "Team",
        list(choices),
        index=None,  # until a team is picked here, on Standings or on a card
        format_func=choices.get,
        placeholder="Pick a team, or open one from Standings",
        key="team",
        persist_state="page",
        filter_mode="contains",
    )
    race = period.is_race
    if team_id is not None and (summary := views.team_summary(standings, team_id, race)):
        for column, (label, value) in zip(st.columns(len(summary)), summary, strict=True):
            column.metric(label, value, help=views.stat_help(label))
        ranked = "" if race else " Place and GB rank these dates only."
        st.caption(f"Source: Retrosheet. {views.sentence(period.describe())}.{ranked}")
    side, category = side_and_category("team")
    if team_id is None:
        return
    team_lines = run("team_lines", period=period)
    rows = views.for_team(team_lines, team_id, side, category)
    st.markdown(f"**{choices[team_id]}: {side.lower()}, {category}, {period.describe()}**")
    minimum = views.team_minimum(run("team_qualifiers", period=period), team_id, side)
    if minimum and st.toggle(
        views.qualified_label(minimum, side),
        key="team_qualified",
        persist_state="page",
        help="Only players who reached the minimum for this team in this period: 3.1 PA per "
        "team game for batters, 1 IP per team game for pitchers, as on Leaders.",
    ):
        rows = views.qualified_only(rows, team_lines, team_id, side, minimum)
    show_table(
        rows,
        views.LAYOUTS["lines", side, category],
        hide=("teams",),
        headers=views.SIDE_HEADERS,
        explained=True,
        key=views.table_key(st.session_state, "team_table", team_id, side, category, period),
        opens="player",
        came_from=("Teams", views.team_name(standings, team_id)),
    )


ROLE_LABELS = {"two_way": "Two-way player", "pitcher": "Pitcher", "batter": "Batter"}


def players_tab(period: Period) -> None:
    lines = run("player_lines", period=period)
    choices = dict(views.players(lines))
    player_id = st.selectbox(
        "Player",
        list(choices),
        index=None,
        format_func=choices.get,
        placeholder="Type a name",
        key="player",
        persist_state="page",
        filter_mode="contains",
    )
    if player_id is None:
        st.info("Pick a player above, or open one from Leaders or Teams.")
        top_players(period)
        return
    player_card(period, lines, player_id, choices[player_id])


def top_players(period: Period) -> None:
    """Buttons for the period's top five in WAR, so an empty Players view has a start."""
    rows = run(
        "leaders",
        side="Batting",
        category="Advanced",
        period=period,
        stat="war",
        limit=5,
    )
    if not rows:
        return
    st.caption(f"Or start with the top five in WAR (batting plus pitching), {period.describe()}:")
    row = st.container(horizontal=True)
    for player in rows[:5]:
        name = player["player_name"] or player["player_id"]
        row.button(
            f"{name} ({player.get('team_codes') or player.get('teams')})",
            key=f"top_player|{player['player_id']}",
            on_click=views.show_player,
            args=(st.session_state, player["player_id"]),
        )


def player_card(period: Period, lines: dict, player_id: str, label: str) -> None:
    """Headline numbers, then the Standard, Advanced and Statcast tables, one under another."""
    mine = views.lines_for(lines, player_id)
    role = run("roles", season=period.season).get(player_id, "batter")
    team_lines = run("team_lines", period=period)
    card_buttons(views.player_teams(team_lines, player_id))
    st.markdown(f"### {label.split(' · ')[0]}")
    st.caption(f"{ROLE_LABELS[role]} · {period.describe()}")
    sides = views.card_sides(role, mine)
    if not sides:
        st.info("No lines for this period.")
        return
    side = sides[0]
    if len(sides) > 1:
        side = st.radio("Stats", sides, horizontal=True, key="player_side", persist_state="page")
    tiles = views.card_tiles(mine, side)
    if role == "two_way" and (total := views.total_war_tile(mine)):
        tiles.insert(1, total)  # beside the WAR for the side shown
    for column, (name, value, _) in zip(st.columns(max(len(tiles), 4)), tiles, strict=False):
        column.metric(name, value, help=views.stat_help(name))
    if tiles:
        st.caption(views.tiles_caption(tiles))
    explained: list[str] = []
    for category in CATEGORIES:
        st.markdown(f"**{category}**")
        rows = views.card_rows(mine, team_lines, player_id, side, category)
        if not rows:
            st.caption(f"No {category} {side.lower()} line for this period.")
            continue
        hide = ("player_name",) if len(rows) > 1 else ("player_name", "teams")
        layout = views.LAYOUTS["lines", side, category]
        show_table(rows, layout, hide=hide, headers=views.SIDE_HEADERS)
        explained += [c.name for c in views.columns(rows, layout, hide=hide)]
    if explained:  # under the last table, where the other views put it
        explain(explained)
    other = [s for s in SIDES if s not in sides and (s, "Standard") in mine]
    for other_side in other:
        did = "batted" if other_side == "Batting" else "pitched"
        with st.expander(f"Also {did}"):
            show_table(
                mine[other_side, "Standard"],
                views.LAYOUTS["lines", other_side, "Standard"],
                hide=("player_name", "teams"),
            )


def card_buttons(teams: Rows) -> None:
    """Above a card: back to where it was opened from, and each of the player's team pages."""
    state = st.session_state
    row = st.container(horizontal=True)
    if came_from := state.get("came_from"):
        row.button(
            f"Back to {came_from[1]}",
            icon=":material/arrow_back:",
            key="card_back",
            on_click=views.go_back,
            args=(state,),
        )
    for team in teams:
        row.button(
            f"{team['team_name']} team page",
            key=f"card_team|{team['team_id']}",
            on_click=views.show_team,
            args=(state, team["team_id"]),
        )


def explain(keys: list[str], where: Any = None) -> None:
    """A "What do these columns mean?" button listing the stats among `keys`; it works on
    phones too. `where` is the container to draw it in (the page by default)."""
    if text := views.explanations(keys):
        with (where or st).popover("What do these columns mean?"):
            st.markdown(text)


def glossary_tab() -> None:
    """Every stat the dashboard shows, grouped as the tabs are, from context/glossary.md."""
    st.caption("What each stat means, a rough guide to what's good, and where it comes from.")
    sections = views.glossary_sections()
    st.markdown(" · ".join(f"[{group}](#{views.anchor(group)})" for group, _ in sections))
    for group, text in sections:
        st.markdown(f"##### {group}")
        st.markdown(text)


def make_agent() -> Agent:
    """A new agent for each question, so edits to context/ apply at once. Tests replace it."""
    return Agent(DB_PATH)


STARTERS = (
    "Who led the AL in home runs?",
    "How did Cal Raleigh hit in July?",
    "Which team won the most one-run games?",
    "Whose slider gets the most swings and misses?",
)


THUMBS = ("down", "up")  # in the order st.feedback numbers them
FITS_IN_LIST = 6  # past chats shown without scrolling
LIST_HEIGHT = 290  # pixels, for a longer list: it fits under the button on a small laptop
LIST_WIDTH = 420  # pixels, or the screen's width when that is less


def ask_tab() -> None:
    """Chat with the agent. Each reply lists the tools it used and the SQL behind it."""
    st.caption(views.ask_intro(run("seasons")))
    if not chat.has_api_key():
        st.warning(
            "No ANTHROPIC_API_KEY is set. Add one to .env (see .env.example) and restart "
            "`saber dashboard` to use the chat."
        )
    turns: list[dict[str, Any]] = st.session_state.setdefault("ask_turns", [])
    history: list[dict[str, Any]] = st.session_state.setdefault("ask_history", [])
    chat_bar()
    follow_ups = st.empty()  # filled as soon as a question is asked, so the page doesn't shift

    answers = 0
    for number, turn in enumerate(turns):
        show_turn(turn, number, answers)
        answers += "error" not in turn

    question = None
    # A question still waiting when the page is drawn again was interrupted: an answer or an
    # error clears it.
    stopped = st.session_state.get("ask_waiting")
    stopped_turn = st.empty()
    if stopped:
        with stopped_turn.container():
            if show_stopped(stopped):
                question = stopped
    new_turn = st.container()  # above the question box, where the answer will be
    starters = st.empty()
    if not turns and not stopped:
        with starters.container():
            st.caption("Try one of these, or ask your own below:")
            row = st.container(horizontal=True, gap="xsmall")
            for number, text in enumerate(STARTERS):
                if row.button(text, key=f"ask_starter_{number}"):
                    question = text
    question = st.chat_input("Ask a question, such as: Who led the AL in home runs?") or question
    if turns or question:
        follow_ups.caption(
            "Follow-ups remember this conversation. It is saved after each answer; start "
            "another with New chat above."
        )
    if not question:
        return
    st.session_state["ask_waiting"] = question
    stopped_turn.empty()
    starters.empty()
    with new_turn.chat_message("user"):  # show the question at once, before the answer comes
        st.markdown(question)
    asked_at = history_files.now()
    turn: dict[str, Any] = {"question": question, "asked_at": asked_at.isoformat()}
    # The agent gets a copy: after Stop it can still be running when the next question is asked.
    new_history = list(history)
    with (
        new_turn,
        st.spinner("Looking that up in the stats tables. Most answers take 5 to 20 seconds."),
    ):
        try:
            agent = make_agent()
            answer = agent.ask(question, new_history, before_request=end_if_stopped)
        except Exception as error:  # an API failure: say so and keep the conversation
            turn["error"] = describe_api_error(error)
        else:
            turn |= {
                "text": answer.text,
                "steps": answer.steps,
                "usage": answer.usage,
                "model": getattr(agent, "model", None),
            }
    # Streamlit ends a stopped run here at the latest, so nothing below happens after Stop.
    st.session_state["ask_waiting"] = None
    turns.append(turn)
    if "error" not in turn:
        history[:] = new_history
        save_current_chat(turns, history, asked_at)
    st.rerun()  # draw the new turn with the earlier ones


def end_if_stopped() -> None:
    """End this run if Stop or another control was clicked while the agent worked.

    Streamlit interrupts a script only when it calls Streamlit, and the agent never does.
    Reading the session state counts as a call.
    """
    st.session_state.get("ask_waiting")


def show_stopped(question: str) -> bool:
    """A question that was interrupted before its answer. True when "Ask again" is clicked."""
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        st.info("Stopped before an answer. Nothing was saved.")
        row = st.container(horizontal=True, gap="small")
        again = row.button(
            "Ask again",
            key="ask_stopped_again",
            help="Sends the question again. It is charged as a new question.",
        )
        row.button("Dismiss", key="ask_stopped_dismiss", on_click=dismiss_stopped)
    return again


def dismiss_stopped() -> None:
    """Forget a question that was interrupted. It was never saved."""
    st.session_state["ask_waiting"] = None


def save_current_chat(
    turns: list[dict[str, Any]], history: list[dict[str, Any]], updated: Any
) -> None:
    """Save the open chat after an answer, giving it an id the first time."""
    state = st.session_state
    if not state.get("ask_chat_id"):
        state["ask_chat_id"] = history_files.new_chat_id(updated)
        state["ask_chat_created"] = updated
    history_files.save_chat(
        state["ask_chat_id"], turns, history, created=state["ask_chat_created"], updated=updated
    )
    state["ask_chat_updated"] = updated
    forget_state("ask_rating_outcome_")  # any rating that couldn't be saved before is saved now


def start_new_chat() -> None:
    """Empty the Ask tab. The chat that was open is already saved."""
    state = st.session_state
    state["ask_turns"] = []
    state["ask_history"] = []
    state["ask_chat_id"] = None
    state["ask_confirm_delete"] = None
    dismiss_stopped()
    forget_chat_display()


def open_chat(chat_id: str) -> None:
    """Reopen a saved chat: its turns to show and its history, so follow-ups work.

    The list closes either way. If the file can't be read, the chat that was open stays.
    """
    state = st.session_state
    state["ask_past_chats"] = False
    try:
        saved = history_files.load_chat(chat_id)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        state["ask_open_failed"] = True
        return
    state["ask_turns"] = saved["turns"]
    state["ask_history"] = saved["history"]
    state["ask_chat_id"] = chat_id
    state["ask_chat_created"] = saved["created"]
    state["ask_chat_updated"] = saved["updated"]
    state["ask_confirm_delete"] = None
    dismiss_stopped()
    forget_chat_display()


def delete_chat(chat_id: str) -> None:
    """Delete a chat after its confirm button. If it was open, the Ask tab empties."""
    history_files.delete_chat(chat_id)
    if st.session_state.get("ask_chat_id") == chat_id:
        start_new_chat()
    st.session_state["ask_confirm_delete"] = None
    st.session_state["ask_past_chats"] = True  # stay open, to delete another


def ask_to_delete(chat_id: str | None) -> None:
    st.session_state["ask_confirm_delete"] = chat_id


def forget_state(*prefixes: str) -> None:
    """Drop the session values whose keys start with any of these."""
    for key in [key for key in st.session_state if str(key).startswith(prefixes)]:
        del st.session_state[key]


def forget_chat_display() -> None:
    """Fold "Technical details" and drop rating messages, so another chat opens without them."""
    forget_state("ask_details_", "ask_rating_outcome_")


def chat_bar() -> None:
    """The row at the top of Ask: New chat, and Past chats, which opens the list of them."""
    chats = history_files.list_chats()
    row = st.container(horizontal=True, gap="small")
    row.button("New chat", key="ask_new_chat", icon=":material/add:", on_click=start_new_chat)
    # on_change="rerun" keeps whether the list is open in the session state, so that open_chat
    # can close it.
    past = row.popover(
        f"Past chats ({len(chats)})" if chats else "Past chats",
        key="ask_past_chats",
        on_change="rerun",
    )
    with past:
        past_chats(chats)
    if st.session_state.pop("ask_open_failed", False):
        st.error("This chat couldn't be opened.")


def past_chats(chats: list[dict[str, Any]]) -> None:
    """Saved chats, newest first, under Today, Yesterday and Earlier.

    The open chat's button is highlighted. Delete asks first, then moves the file to
    data/chats/deleted/.
    """
    if not chats:
        st.caption("Your chats are saved here after each answer.")
        return
    older = len(chats) - history_files.LISTED
    show_older = older > 0 and st.session_state.get("ask_show_older")
    shown = chats if show_older else chats[: history_files.LISTED]
    today = history_files.now().date()
    group = None
    # A long list scrolls; a short one is only as tall as it needs to be.
    height = LIST_HEIGHT if len(shown) > FITS_IN_LIST else "content"
    with st.container(height=height, width=LIST_WIDTH, border=False, gap="xxsmall"):
        for saved in shown:
            label = history_files.group_label(saved["updated"], today)
            if label != group:
                group = label
                st.caption(label)
            chat_entry(saved)
    if older > 0:
        st.toggle(f"Show older chats ({older})", key="ask_show_older")


def chat_entry(saved: dict[str, Any]) -> None:
    """One chat in the list: its title to open it and a delete button, or the confirm step."""
    chat_id, title = saved["id"], saved["title"]
    if st.session_state.get("ask_confirm_delete") == chat_id:
        with st.container(border=True):
            st.markdown("**Delete this chat?**")
            st.markdown(title)
            st.caption("It leaves this list. A copy stays in data/chats/deleted, with any ratings.")
            row = st.container(horizontal=True)
            row.button(
                "Delete",
                key=f"ask_delete_yes_{chat_id}",
                type="primary",
                on_click=delete_chat,
                args=(chat_id,),
            )
            row.button(
                "Cancel", key=f"ask_delete_no_{chat_id}", on_click=ask_to_delete, args=(None,)
            )
        return
    # A row that never wraps keeps the delete button beside its own chat at every width. The
    # title sits in a container that takes the space left over, so the titles line up.
    row = st.container(horizontal=True, wrap=False, vertical_alignment="center", gap="small")
    is_open = st.session_state.get("ask_chat_id") == chat_id
    row.container().button(
        title,
        key=f"ask_open_{chat_id}",
        type="secondary" if is_open else "tertiary",
        on_click=open_chat,
        args=(chat_id,),
        wrap=False,  # a long title is cut with an ellipsis
    )
    row.button(
        "",
        key=f"ask_delete_{chat_id}",
        icon=":material/delete:",
        help=f"Delete: {title}",
        type="tertiary",
        on_click=ask_to_delete,
        args=(chat_id,),
    )


def show_turn(turn: dict[str, Any], number: int, answer_number: int) -> None:
    """One question and its reply, with the steps behind the reply folded away: plain steps
    and their SQL first, the tools' names, arguments and token use behind a toggle."""
    with st.chat_message("user"):
        st.markdown(turn["question"])
    with st.chat_message("assistant"):
        if "error" in turn:
            st.error(turn["error"])
            return
        st.markdown(turn["text"])
        steps = turn["steps"]
        label = f"How this was found ({len(steps)} step{'s' if len(steps) != 1 else ''})"
        with st.expander(label, expanded=False):
            if not steps:
                st.markdown("No data was looked up for this reply.")
            for step_number, step in enumerate(steps, start=1):
                st.markdown(chat.step_title(step_number, step))
                if step.sql:
                    st.code(step.sql, language="sql", wrap_lines=True)
            if st.toggle("Technical details", key=f"ask_details_{number}"):
                for step_number, step in enumerate(steps, start=1):
                    st.caption(f"{step_number}. Tool `{step.tool}`")
                    if arguments := chat.step_arguments(step):
                        st.code(arguments, language="json", wrap_lines=True)
                st.caption(chat.usage_line(turn["usage"]))
        rating_buttons(turn, answer_number)


def rating_buttons(turn: dict[str, Any], number: int) -> None:
    """Thumbs up or down under a reply. A thumbs down is saved at once, then asks why.

    `number` counts the chat's answers from 0, leaving out failed questions, as its file does.
    """
    state = st.session_state
    feedback = turn.get("feedback") or {}
    rating = feedback.get("rating")
    # The chat's id is in the keys, so a rating never carries over to another chat.
    chat_id = state.get("ask_chat_id")
    key = f"{chat_id}_{number}"
    row = st.container(horizontal=True, vertical_alignment="center", gap="small")
    row.caption("Was this answer helpful?", width="content")
    row.feedback(
        "thumbs",
        key=f"ask_rating_{key}",
        default=THUMBS.index(rating) if rating else None,
        on_change=rate_answer,
        args=(chat_id, number),
    )
    outcome = state.get(f"ask_rating_outcome_{key}")
    if outcome == "failed":  # stays until a save works
        st.error("Your rating couldn't be saved.")
    elif rating:
        st.caption(chat.rating_line(rating, feedback.get("reason")))
    elif outcome == "removed":
        st.caption("Rating removed.")  # once: an unrated answer shows only the thumbs
        del state[f"ask_rating_outcome_{key}"]
    if rating == "down":
        # Not in a form: a form holds the text back until its button is pressed. This saves as
        # soon as the box loses focus, which a click on the button, a tab or a chat also causes.
        st.text_area(
            "What was wrong with this answer? (optional)",
            value=feedback.get("reason", ""),
            key=f"ask_reason_{key}",
            max_chars=1000,
            placeholder="Such as: a wrong number, or it answered a different question",
            on_change=rate_answer,
            args=(chat_id, number),
        )
        st.button(
            "Save reason",
            key=f"ask_reason_save_{key}",
            on_click=rate_answer,
            args=(chat_id, number),
        )


def rate_answer(chat_id: str, number: int) -> None:
    """Save what the thumbs and the reason box hold. Clicking a chosen thumb again clears it.

    One click can both leave the reason box and open another chat, so the rating goes to the
    chat it was given in, which may no longer be the open one.
    """
    state = st.session_state
    key = f"{chat_id}_{number}"
    is_open = state.get("ask_chat_id") == chat_id
    now = history_files.now()
    try:
        if is_open:
            turns, history = state["ask_turns"], state["ask_history"]
            created, updated = state["ask_chat_created"], state.get("ask_chat_updated") or now
        else:
            saved = history_files.load_chat(chat_id)
            turns, history = saved["turns"], saved["history"]
            created, updated = saved["created"], saved["updated"]
        turn = [turn for turn in turns if "error" not in turn][number]
        thumb = state.get(f"ask_rating_{key}")
        reason = state.get(f"ask_reason_{key}")
        if reason is None:  # the box isn't shown, so keep the reason given before
            reason = (turn.get("feedback") or {}).get("reason", "")
        rating = None if thumb is None else THUMBS[thumb]
        turn["feedback"] = history_files.make_feedback(rating, reason, now)
        # Keep the chat's own time, so rating an old answer doesn't move it up the list.
        history_files.save_chat(chat_id, turns, history, created=created, updated=updated)
    except OSError:
        state[f"ask_rating_outcome_{key}"] = "failed"
    else:
        state[f"ask_rating_outcome_{key}"] = None if rating else "removed"


def site_header() -> None:
    """The site's name, what it covers and how current it is (from the loaded games)."""
    latest = run("seasons")[0]
    _, through = run("season_dates", season=latest)
    st.markdown("#### Saber")
    st.caption(
        "MLB standings, leaders, teams and players, with plain-English stat definitions, and "
        f"a chat that answers questions about them. Data through {through:%b} {through.day}, "
        f"{through.year}."
    )


EXPLORE_TABS = {
    "Standings": standings_tab,
    "Leaders": leaders_tab,
    "Teams": teams_tab,
    "Players": players_tab,
}


def explore_tab() -> None:
    """The dashboard: one view at a time, chosen in a row of buttons, under the period bar."""
    st.session_state.setdefault("explore_view", views.EXPLORE_VIEWS[0])
    view = st.segmented_control(
        "View",
        views.EXPLORE_VIEWS,
        required=True,
        key="explore_view",
        label_visibility="collapsed",
        persist_state="page",  # kept during a visit to Ask
    )
    if view == "Glossary":
        glossary_tab()
        return
    period = choose_period()
    if not run("standings", period=period):
        st.info(views.no_games(period))
        return
    EXPLORE_TABS[view](period)


def main() -> None:
    st.set_page_config(page_title="Saber", layout="wide")
    site_header()
    ask, explore = st.tabs(["Ask", "Explore"], key="main_tab", on_change="rerun")
    if ask.open:
        with ask:
            ask_tab()
    if explore.open:
        with explore:
            explore_tab()
    st.divider()
    st.caption(views.CREDITS)


main()
