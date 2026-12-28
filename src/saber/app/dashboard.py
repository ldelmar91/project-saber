"""The Streamlit dashboard: standings, leaderboards and player lines.

Run it with `uv run saber dashboard`. This file only draws widgets; saber.app.views decides
which saber.metrics function to call, and every number comes from one.
"""

from __future__ import annotations

from typing import Any

import duckdb
import streamlit as st

from saber.app import views
from saber.app.views import Period
from saber.config import get_settings
from saber.metrics import Rows

DB_PATH = get_settings().db_path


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


def show_table(rows: Rows, stat: str | None = None, hide: tuple[str, ...] = ()) -> None:
    """A table of metric rows with readable headers, then a caption naming its source."""
    if not rows:
        st.info("No rows for this choice.")
        return
    shown = views.columns(rows, stat, hide)
    config = {
        column.name: (
            st.column_config.NumberColumn(column.header, format=column.number_format)
            if column.number_format
            else st.column_config.Column(column.header)
        )
        for column in shown
    }
    st.dataframe(
        rows,
        column_order=[column.name for column in shown],
        column_config=config,
        hide_index=True,
    )
    st.caption(views.sources(rows))


def choose_period() -> Period:
    """The sidebar: a loaded season (latest by default), then the whole season or dates."""
    st.sidebar.header("Period")
    season = st.sidebar.selectbox("Season", run("seasons"))
    first, last = run("season_dates", season=season)
    if st.sidebar.radio("Show", ("Whole season", "Date range")) == "Whole season":
        return Period(season)
    picked = st.sidebar.date_input(
        "Dates (both included)", value=(first, last), min_value=first, max_value=last
    )
    if not isinstance(picked, tuple) or len(picked) != 2:
        st.sidebar.info("Pick an end date.")
        st.stop()
    return Period(season, picked[0], picked[1])


def standings_tab(period: Period) -> None:
    st.subheader(f"Standings, {period.describe()}")
    rows = run("standings", period=period)
    for league in ("AL", "NL"):
        for division in ("East", "Central", "West"):
            group = [r for r in rows if r["league"] == league and r["division"] == division]
            if group:
                st.markdown(f"**{league} {division}**")
                show_table(group, hide=("league", "division"))


def leaders_tab(period: Period) -> None:
    board = st.radio("Leaderboard", views.BOARDS, horizontal=True)
    if period.by_dates and not views.has_dates(board):
        st.info(f"{board} values are season totals only. Choose Whole season to see them.")
        return
    left, middle, right, far_right = st.columns(4)
    stat = left.selectbox("Stat", views.BOARD_STATS[board], format_func=views.stat_label)
    league = middle.selectbox("League", views.leagues(board))
    role = "batter"
    if board == "Savant":
        role = right.radio(
            "Players", ("batter", "pitcher"), format_func=lambda r: f"{r}s".capitalize()
        )
    limit = far_right.number_input("Top", min_value=1, max_value=100, value=10)
    st.subheader(views.describe_leaders(board, stat, league, role, period))
    rows = run(
        "leaders",
        board=board,
        period=period,
        stat=stat,
        league=league,
        role=role,
        limit=int(limit),
    )
    show_table(rows, stat)


def players_tab(period: Period) -> None:
    lines = run("player_lines", period=period)
    choices = dict(views.players(lines))
    player_id = st.selectbox(
        "Player",
        list(choices),
        index=None,
        format_func=choices.get,
        placeholder="Type a name",
    )
    if player_id is None:
        return
    st.subheader(f"{choices[player_id]}, {period.describe()}")
    for kind, rows in views.lines_for(lines, player_id).items():
        st.markdown(f"**{kind}**")
        show_table(rows, hide=("player_name",))


def main() -> None:
    st.set_page_config(page_title="Saber", layout="wide")
    st.title("Saber")
    period = choose_period()
    standings, leaders, players = st.tabs(["Standings", "Leaders", "Players"])
    with standings:
        standings_tab(period)
    with leaders:
        leaders_tab(period)
    with players:
        players_tab(period)


main()
