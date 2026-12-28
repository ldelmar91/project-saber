"""The Streamlit dashboard: standings, leaderboards, teams, player cards and the Ask chat.

Run it with `uv run saber dashboard`. This file only draws widgets; saber.app.views decides
which saber.metrics function to call, and every number comes from one. The Ask tab hands
questions to saber.agent.loop.Agent; saber.app.chat formats its steps.
"""

from __future__ import annotations

from functools import partial
from typing import Any

import duckdb
import streamlit as st

from saber.app import reload

# Before the other saber imports: a running server must not mix old and new saber modules.
CODE_VERSION = reload.forget_changed_modules()

from saber.agent.loop import Agent, describe_api_error  # noqa: E402
from saber.app import chat, views  # noqa: E402
from saber.app.views import CATEGORIES, PERIOD_KINDS, SIDES, Period  # noqa: E402
from saber.config import get_settings  # noqa: E402
from saber.metrics import Rows  # noqa: E402

reload.stamp_modules(CODE_VERSION)
DB_PATH = get_settings().db_path
WIDE_COLUMNS = {"player_name", "team_name"}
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
    say_how: bool = True,
) -> None:
    """A table sized to its rows, in its layout's order, then a caption naming its source.

    Every header has a tooltip; with `explained`, a "What do these mean?" button comes first.
    With a `key` and `opens` ("player" or "team"), ticking a row opens that player's card
    (with `came_from` for its Back button) or that team's page. A player table also gets an
    "Open a player's card" picker under it, which works from the keyboard. `say_how=False`
    leaves the "Tick the box" sentence to the caller, for a grid of small tables.
    """
    if not rows:
        st.info("No rows for this choice.")
        return
    shown = views.columns(rows, layout, stat, hide, headers=headers)
    if explained:
        explain([column.name for column in shown])
    config = {}
    for column in shown:
        width = "medium" if column.name in WIDE_COLUMNS else None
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
        height="content",
        placeholder="",
        key=key,
        on_select=partial(_open_row, key, opens, ids, labels, came_from) if clickable else "ignore",
        selection_mode="single-row",
    )
    names = tuple(column.name for column in shown)
    if clickable and say_how:
        note = views.join_caption(note, TICK_NOTES[opens])
    st.caption(views.join_caption(views.caption(rows, names), note))
    if clickable and opens == "player":
        _player_picker(f"{key}|picker", rows, came_from)


TICK_NOTES = {
    "player": "Tick the box at the left of a row to open that player's card on the Players tab",
    "team": "Tick the box at the left of a row to open that team on the Teams tab",
}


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


def choose_period() -> Period:
    """The period bar: a loaded season (latest by default), then the whole season, the season
    through a date, or a date range. Dates are picked with a slider or typed in boxes, kept in
    sync, and a range is always complete, so the page never waits on half a choice."""
    bar = st.expander("Season and dates", expanded=True, key="period_bar")
    season_column, kind_column, quick_column = bar.columns([1, 2, 1])
    season = season_column.selectbox("Season", run("seasons"), key="season", persist_state="page")
    first, last = run("season_dates", season=season)
    _remember_dates(season, first, last)
    quick = views.quick_periods(first, last, run("all_star_break", season=season))
    quick_column.selectbox(
        "Quick period",
        list(quick),
        index=None,
        placeholder="Pick one",
        key="quick_period",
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
    start, end = state.date_range
    return views.make_period(
        kind, season, first, last, start, state.as_of if kind == "Season as of" else end
    )


# ---- Tabs ---------------------------------------------------------------------------------


NO_GAMES = "No games were played in this period."
TIE_RULE = "Ties are shown as ties; MLB's tiebreakers are not applied."


def standings_tab(period: Period) -> None:
    """Division, League and MLB standings; ticking a team's row opens it on the Teams tab."""
    state = st.session_state
    explain(["status", *views.STANDINGS_LAYOUT])
    division, league, mlb = st.tabs(["Division", "League", "MLB"])
    # A date range isn't a race to a finish, so it has no division or wild-card labels.
    race = not (period.by_dates and not period.as_of)
    with division:
        rows = views.add_standings_columns(run("standings", period=period, group_by="division"))
        if not rows:
            st.info(NO_GAMES)
        notes = views.tie_notes(rows) if race else []
        for column, league_name in zip(st.columns(2), ("AL", "NL"), strict=True):
            for division_name in ("East", "Central", "West"):
                group = [
                    r for r in rows if r["league"] == league_name and r["division"] == division_name
                ]
                if group:
                    with column:
                        st.markdown(f"**{league_name} {division_name}**")
                        show_table(
                            group,
                            views.STANDINGS_LAYOUT,
                            headers=views.STANDINGS_HEADERS,
                            hide=("league", "division", "status", "wild_card_games_behind"),
                            key=views.table_key(
                                state, "standings", league_name, division_name, period
                            ),
                            opens="team",
                            say_how=False,
                        )
        if rows:
            st.caption(views.join_caption(*notes, TIE_RULE if notes else "", TICK_NOTES["team"]))
    with league:
        rows = views.add_standings_columns(run("standings", period=period, group_by="league"))
        if not rows:
            st.info(NO_GAMES)
        for column, league_name in zip(st.columns(2), ("AL", "NL"), strict=True):
            group = [r for r in rows if r["league"] == league_name]
            if not group:
                continue
            with column:
                if race:
                    st.markdown(f"**{league_name}**: division leaders, then the wild-card race")
                    show_table(
                        views.wild_card_order(group),
                        views.STANDINGS_LAYOUT,
                        headers=views.STANDINGS_HEADERS,
                        hide=("league", "division", "games_behind"),
                        note=views.join_caption(*views.tie_notes(group), TIE_RULE),
                        key=views.table_key(state, "standings", league_name, period),
                        opens="team",
                    )
                else:
                    st.markdown(f"**{league_name}**")
                    show_table(
                        group,
                        views.STANDINGS_LAYOUT,
                        headers=views.STANDINGS_HEADERS,
                        hide=("league", "status", "wild_card_games_behind"),
                        key=views.table_key(state, "standings", league_name, period),
                        opens="team",
                    )
    with mlb:
        rows = views.add_standings_columns(run("standings", period=period, group_by="mlb"))
        if not rows:
            st.info(NO_GAMES)
            return
        show_table(
            rows,
            views.STANDINGS_LAYOUT,
            hide=("division", "status", "wild_card_games_behind"),
            headers=views.STANDINGS_HEADERS,
            key=views.table_key(state, "standings", "MLB", period),
            opens="team",
        )


CATEGORY_CAPTIONS = (
    "Box-score counts",
    "FanGraphs, adjusted for park and league",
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
    side, category = side_and_category("leaders")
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
    if not choices:
        st.info("No team played in this period.")
        return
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
    race = not (period.by_dates and not period.as_of)  # a date range isn't a race
    if team_id is not None and (summary := views.team_summary(standings, team_id, race)):
        for column, (label, value) in zip(st.columns(len(summary)), summary, strict=True):
            column.metric(label, value, help=views.stat_help(label))
        ranked = "" if race else " Place and GB rank these dates only."
        st.caption(f"Source: Retrosheet. {views.sentence(period.describe())}.{ranked}")
    side, category = side_and_category("team")
    if team_id is None or season_only_note(category, period):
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
    note = ""
    if category == "Advanced" and views.has_traded_players(rows):
        note = "Traded players' Advanced values cover every team they played for."
    show_table(
        rows,
        views.LAYOUTS["lines", side, category],
        hide=() if category == "Advanced" else ("teams",),
        note=note,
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
        return
    player_card(period, lines, player_id, choices[player_id])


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
    if role == "two_way" and (summary := views.fwar_summary(mine)):
        own = summary[views.ADVANCED_SIDE_STAT[side]]
        if own is not None:
            tiles.insert(1, (f"{side} fWAR", f"{own:.1f}", views.SOURCE_NAMES["fangraphs"]))
    for column, (name, value, _) in zip(st.columns(max(len(tiles), 4)), tiles, strict=False):
        column.metric(name, value, help=views.stat_help(name))
    if tiles:
        st.caption(views.tiles_caption(tiles))
    explain([key for category in CATEGORIES for key in views.LAYOUTS["lines", side, category]])
    for category in CATEGORIES:
        st.markdown(f"**{category}**")
        if category == "Advanced" and period.by_dates:
            st.caption("FanGraphs' season totals can't be cut by date. Choose Whole season.")
            continue
        rows = views.card_rows(mine, team_lines, player_id, side, category)
        if not rows:
            st.caption(f"No {category} {side.lower()} line for this period.")
            continue
        show_table(
            rows,
            views.LAYOUTS["lines", side, category],
            hide=("player_name",) if len(rows) > 1 else ("player_name", "teams"),
            headers=views.SIDE_HEADERS,
        )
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


def explain(keys: list[str]) -> None:
    """A "What do these mean?" button listing the stats in a table; it works on phones too."""
    if text := views.explanations(keys):
        with st.popover("What do these mean?"):
            st.markdown(text)


def glossary_tab() -> None:
    """Every stat the dashboard shows, grouped as the tabs are, from context/glossary.md."""
    st.caption("What each stat means, a rough guide to what's good, and where it comes from.")
    for group, text in views.glossary_sections():
        st.markdown(f"##### {group}")
        st.markdown(text)


def make_agent() -> Agent:
    """A new agent for each question, so edits to context/ apply at once. Tests replace it."""
    return Agent(DB_PATH)


def ask_tab() -> None:
    """Chat with the agent. Each reply lists the tools it used and the SQL behind it."""
    st.caption(
        "Ask about the loaded seasons in plain words. Answers come from the same data as the "
        "other tabs, and each one shows how it was found. The period above doesn't apply here."
    )
    if not chat.has_api_key():
        st.warning(
            "No ANTHROPIC_API_KEY is set. Add one to .env (see .env.example) and restart "
            "`saber dashboard` to use the chat."
        )
    turns: list[dict[str, Any]] = st.session_state.setdefault("ask_turns", [])
    history: list[dict[str, Any]] = st.session_state.setdefault("ask_history", [])
    if turns and st.button("New conversation", key="ask_reset"):
        turns.clear()
        history.clear()

    for turn in turns:
        show_turn(turn)

    question = st.chat_input("Ask a question, such as: Who led the AL in home runs?")
    if not question:
        return
    turn: dict[str, Any] = {"question": question}
    with st.spinner("Looking it up..."):
        try:
            answer = make_agent().ask(question, history)
        except Exception as error:  # an API failure: say so and keep the conversation
            turn["error"] = describe_api_error(error)
        else:
            turn |= {"text": answer.text, "steps": answer.steps, "usage": answer.usage}
    turns.append(turn)
    st.rerun()  # draw the new turn above the question box, with the earlier ones


def show_turn(turn: dict[str, Any]) -> None:
    """One question and its reply, with the steps behind the reply folded away."""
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
            for number, step in enumerate(steps, start=1):
                st.markdown(chat.step_title(number, step))
                if arguments := chat.step_arguments(step):
                    st.code(arguments, language="json")
                if step.sql:
                    st.code(step.sql, language="sql")
            st.caption(chat.usage_line(turn["usage"]))


def main() -> None:
    st.set_page_config(page_title="Saber", layout="wide")
    title = st.empty()
    period = choose_period()
    title.markdown(f"#### Saber · {period.describe()}")
    standings, leaders, teams, players, ask, glossary = st.tabs(
        ["Standings", "Leaders", "Teams", "Players", "Ask", "Glossary"],
        key="main_tab",
        on_change="rerun",
    )
    with standings:
        standings_tab(period)
    with leaders:
        leaders_tab(period)
    with teams:
        teams_tab(period)
    with players:
        players_tab(period)
    with ask:
        ask_tab()
    with glossary:
        glossary_tab()


main()
