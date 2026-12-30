"""Tests that tie context/glossary.md to the dashboard and to context/metrics.md.

The glossary is the one home of stat definitions. These tests fail when a dashboard column has
no reviewed definition, when an entry is unused, or when an entry points to a missing formula.
"""

import re

from saber import glossary
from saber.app import views
from saber.config import REPO_DIR

# Columns that name a player or team rather than measure anything.
NAME_COLUMNS = {"rank", "player_name", "team_name", "teams", "league", "division"}


def shown_columns() -> set[str]:
    """Every column the dashboard can show in a table."""
    layouts = [*views.LAYOUTS.values(), views.STANDINGS_LAYOUT, views.NAMES]
    return {name for layout in layouts for name in layout} - NAME_COLUMNS


def test_every_column_the_dashboard_shows_has_a_glossary_entry():
    missing = shown_columns() - set(glossary.by_key())
    assert not missing, f"add these to context/glossary.md: {sorted(missing)}"


def test_every_glossary_entry_is_shown_or_marked_for_the_agent():
    known = shown_columns() | set(views.COLUMNS)
    unused = [
        entry.label
        for entry in glossary.entries()
        if not entry.agent_only and not set(entry.keys) & known
    ]
    assert not unused, f"no dashboard column uses: {unused}"


def test_every_stat_entry_has_the_required_fields():
    for entry in glossary.entries():
        assert entry.means and entry.formula, entry.label
        if not entry.agent_only:
            assert entry.keys and entry.name and entry.source, entry.label
        assert entry.better in {"", "higher", "lower", "higher for batters, lower for pitchers"}
        assert not entry.extra, f"{entry.label} has unknown fields {sorted(entry.extra)}"


def slug(heading: str) -> str:
    """A markdown heading's anchor, as GitHub makes it."""
    return re.sub(r"[^a-z0-9 -]", "", heading.lower()).replace(" ", "-")


def test_every_formula_link_points_to_a_section_of_metrics_md():
    metrics_md = (REPO_DIR / "context" / "metrics.md").read_text(encoding="utf-8")
    anchors = {
        slug(line.lstrip("#").strip()) for line in metrics_md.splitlines() if line.startswith("#")
    }
    for entry in glossary.entries():
        file, anchor = entry.formula_anchor
        assert (file, anchor in anchors) == ("metrics.md", True), (entry.label, anchor)


def test_the_parser_reads_groups_keys_and_fields():
    text = """# Glossary
## Batting
### WAR
- **Key:** `war`, `batter_war`
- **Name:** Wins above replacement
- **Means:** Wins added.
- **Good:** 5 is an All-Star.
- **Better:** higher
- **Formula:** [FanGraphs metrics](metrics.md#fangraphs-metrics)
## Terms
### Qualified
- **Used by:** agent
- **Means:** Enough playing time.
"""
    war, qualified = glossary.parse(text)
    assert (war.group, war.label, war.keys) == ("Batting", "WAR", ("war", "batter_war"))
    assert war.formula_anchor == ("metrics.md", "fangraphs-metrics")
    assert (war.good, war.better) == ("5 is an All-Star.", "higher")
    assert war.tooltip() == "**Wins above replacement**\n\nWins added."  # the Glossary has both
    assert qualified.agent_only and qualified.group == "Terms"


def test_the_glossary_holds_the_definitions_not_the_app():
    # Regression guard for the single-source rule: the app has no definition text of its own.
    app_code = "".join(
        path.read_text(encoding="utf-8")
        for path in (REPO_DIR / "src" / "saber" / "app").glob("*.py")
    )
    assert "weighted on-base" not in app_code.lower()
    assert glossary.by_key()["wrc_plus"].name == "Weighted runs created plus"
