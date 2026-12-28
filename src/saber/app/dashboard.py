"""The Streamlit dashboard: standings, leaderboards, teams and player cards.

Run it with `uv run saber dashboard`. This file only draws widgets; saber.app.views decides
which saber.metrics function to call, and every number comes from one.
"""

from __future__ import annotations

from typing import Any

import duckdb
import streamlit as st

from saber.app import views
from saber.app.views import CATEGORIES, PERIOD_KINDS, SIDES, Period
from saber.config import get_settings
from saber.metrics import Rows

DB_PATH = get_settings().db_path
WIDE_COLUMNS = {"player_name", "team_name", "teams"}


def db_version() -> float:
    """The database file's modified time, so cached results refresh after a load."""
    return DB_PATH.stat().st_mtime if DB_PATH.exists() else 0.0


@st.cache_data(show_spinner=False)
def _run(view: str, version: float, **kwargs: Any) -> Any:
    with views.connect_read_only(DB_PATH) as con:
        return getattr(views, view)(con, **kwargs)


def run(view: str, **kwargs: Any) -> Any:
    """Call a saber.app.views function on a short read-only connection; stop the page on errors."""
    try:
        return _run(view, db_version(), **kwargs)
    except FileNotFoundError as exc:
        st.error(str(exc))
    except duckdb.IOException as exc:
        st.error(f"Can't open the database; is `saber load` running? {exc}")
    except ValueError as exc:
        st.error(str(exc))
    st.stop()


def show_table(
    rows: Rows,
    stat: str | None = None,
    *,
    hide: tuple[str, ...] = (),
    only: tuple[str, ...] = (),
    note: str = "",
) -> None:
    """A table sized to its rows, key stats first, then a caption naming its source."""
    if not rows:
        st.info("No rows for this choice.")
        return
    shown = views.columns(rows, stat, hide, only)
    config = {}
    for column in shown:
        width = "medium" if column.name in WIDE_COLUMNS else None
        if column.is_text:
            config[column.name] = st.column_config.TextColumn(
                column.header or " ", alignment="right", width=width
            )
        elif column.number_format:
            config[column.name] = st.column_config.NumberColumn(
                column.header, format=column.number_format, width=width
            )
        else:
            config[column.name] = st.column_config.Column(column.header or " ", width=width)
    st.dataframe(
        views.display_rows(rows, shown),
        column_order=[column.name for column in shown],
        column_config=config,
        hide_index=True,
        height="content",
        placeholder="",
    )
    st.caption(views.join_caption(views.caption(rows), note))


# ---- The period bar -----------------------------------------------------------------------


DATE_HELP = "Pick from the calendar, or type the month, day and year in turn."


def _sync_dates(source: str) -> None:
    """Keep the date sliders and date boxes showing the same dates (a widget callback)."""
    state = st.session_state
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
    state.setdefault("as_of_slider", state.as_of)
    state.setdefault("as_of_box", state.as_of)
    state.setdefault("range_slider", state.date_range)
    state.setdefault("start_box", state.date_range[0])
    state.setdefault("end_box", state.date_range[1])


def choose_period() -> Period:
    """The period bar: a loaded season (latest by default), then the whole season, the season
    through a date, or a date range. Dates are picked with a slider or typed in boxes, kept in
    sync, and a range is always complete, so the page never waits on half a choice."""
    bar = st.container(border=True)
    season_column, kind_column = bar.columns([1, 3])
    season = season_column.selectbox("Season", run("seasons"), key="season", persist_state="page")
    first, last = run("season_dates", season=season)
    kind = kind_column.radio(
        "Period", PERIOD_KINDS, horizontal=True, key="period_kind", persist_state="page"
    )
    _remember_dates(season, first, last)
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
            help=DATE_HELP,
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
            help=DATE_HELP,
            key="start_box",
            persist_state="page",
            on_change=_sync_dates,
            args=("start_box",),
        )
        end_column.date_input(
            "To",
            **limits,
            format="MM/DD/YYYY",
            help=DATE_HELP,
            key="end_box",
            persist_state="page",
            on_change=_sync_dates,
            args=("end_box",),
        )
    start, end = state.date_range
    return views.make_period(
        kind, season, first, last, start, state.as_of if kind == "Season as of" else end
    )


# ---- Tabs ---------------------------------------------------------------------------------


NO_GAMES = "No games were played in this period."


def standings_tab(period: Period) -> None:
    division, league, mlb = st.tabs(["Division", "League", "MLB"])
    with division:
        rows = views.add_standings_columns(run("standings", period=period, group_by="division"))
        if not rows:
            st.info(NO_GAMES)
        for league_name in ("AL", "NL"):
            for division_name in ("East", "Central", "West"):
                group = [
                    r for r in rows if r["league"] == league_name and r["division"] == division_name
                ]
                if group:
                    st.markdown(f"**{league_name} {division_name}**")
                    show_table(
                        group, hide=("league", "division", "status", "wild_card_games_behind")
                    )
    with league:
        rows = views.add_standings_columns(run("standings", period=period, group_by="league"))
        if not rows:
            st.info(NO_GAMES)
        for league_name in ("AL", "NL"):
            group = [r for r in rows if r["league"] == league_name]
            if group:
                st.markdown(f"**{league_name}**: division leaders, then the wild-card race")
                show_table(
                    views.wild_card_order(group),
                    hide=("league", "games_behind"),
                    note="Ties are shown as ties; MLB's tiebreakers are not applied.",
                )
    with mlb:
        rows = views.add_standings_columns(run("standings", period=period, group_by="mlb"))
        if not rows:
            st.info(NO_GAMES)
            return
        show_table(rows, hide=("division", "status", "wild_card_games_behind"))


def side_and_category(
    prefix: str, period: Period, sides: tuple[str, ...] = SIDES
) -> tuple[str, str]:
    """Batting or Pitching, then Standard, Advanced or Statcast, as two rows of buttons."""
    left, right = st.columns([1, 2])
    side = sides[0]
    if len(sides) > 1:
        side = left.radio(
            "Stats", sides, horizontal=True, key=f"{prefix}_side", persist_state="page"
        )
    category = right.radio(
        "Type", CATEGORIES, horizontal=True, key=f"{prefix}_category", persist_state="page"
    )
    return side, category


def season_only_note(category: str, period: Period) -> bool:
    """Say so, and return True, when Advanced stats are asked for a date period."""
    if period.by_dates and not views.has_dates(category):
        st.info(
            "Advanced stats are FanGraphs' season totals, so they can't be cut by date. "
            "Choose Whole season to see them."
        )
        return True
    return False


def leaders_tab(period: Period) -> None:
    side, category = side_and_category("leaders", period)
    if season_only_note(category, period):
        return
    stat_column, league_column, top_column = st.columns([2, 1, 1])
    stat = stat_column.selectbox(
        "Stat",
        views.LEADER_STATS[side, category],
        format_func=views.stat_label,
        key=f"leaders_stat_{side}_{category}",
        persist_state="page",
    )
    league_key = "leaders_league_mlb" if category == "Advanced" else "leaders_league"
    league = league_column.selectbox(
        "League",
        views.leagues(category),
        key=league_key,
        persist_state="page",
        disabled=category == "Advanced",
        help="FanGraphs values are MLB-wide only." if category == "Advanced" else None,
    )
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
    show_table(rows, stat, only=views.ADVANCED_COLUMNS[side] if category == "Advanced" else ())


def teams_tab(period: Period) -> None:
    choices = dict(views.teams(run("standings", period=period)))
    if not choices:
        st.info("No team played in this period.")
        return
    team_id = st.selectbox(
        "Team",
        list(choices),
        format_func=choices.get,
        key="team",
        persist_state="page",
        filter_mode="contains",
    )
    side, category = side_and_category("team", period)
    if team_id is None or season_only_note(category, period):
        return
    rows = views.for_team(run("team_lines", period=period), team_id, side, category)
    st.markdown(f"**{choices[team_id]}: {side.lower()}, {category}, {period.describe()}**")
    note = ""
    if category == "Advanced" and views.has_traded_players(rows):
        note = "Traded players' Advanced values cover every team they played for."
    show_table(
        rows,
        hide=() if category == "Advanced" else ("teams",),
        only=views.ADVANCED_COLUMNS[side] if category == "Advanced" else (),
        note=note,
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
        return
    mine = views.lines_for(lines, player_id)
    role = run("roles", season=period.season).get(player_id, "batter")
    st.markdown(f"### {choices[player_id]}")
    st.caption(f"{ROLE_LABELS[role]} · {period.describe()}")
    if summary := views.fwar_summary(mine):
        parts = [("fWAR", summary["fwar"])]
        if role == "two_way":
            parts += [("Pitching fWAR", summary["pitching_fwar"])]
            parts += [("Batting fWAR", summary["batting_fwar"])]
        for column, (label, value) in zip(st.columns(4), parts, strict=False):
            column.metric(label, "-" if value is None else f"{value:.1f}")
    sides = views.card_sides(role, mine)
    if not sides:
        st.info("No lines for this period.")
        return
    side, category = side_and_category("player", period, tuple(sides))
    if not season_only_note(category, period):
        rows = mine.get((side, category), [])
        if rows:
            hide = ("player_name", "teams", "season")
            show_table(
                rows, hide=hide, only=views.ADVANCED_COLUMNS[side] if category == "Advanced" else ()
            )
        else:
            st.info(f"No {category} {side.lower()} line for this period.")
    other = [s for s in SIDES if s not in sides and (s, "Standard") in mine]
    for other_side in other:
        did = "batted" if other_side == "Batting" else "pitched"
        with st.expander(f"Also {did}"):
            show_table(mine[other_side, "Standard"], hide=("player_name", "teams", "season"))


def main() -> None:
    st.set_page_config(page_title="Saber", layout="wide")
    title = st.empty()
    period = choose_period()
    title.markdown(f"#### Saber · {period.describe()}")
    standings, leaders, teams, players = st.tabs(["Standings", "Leaders", "Teams", "Players"])
    with standings:
        standings_tab(period)
    with leaders:
        leaders_tab(period)
    with teams:
        teams_tab(period)
    with players:
        players_tab(period)


main()
