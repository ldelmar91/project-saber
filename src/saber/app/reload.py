"""Keep a running dashboard on the saber code that is on disk now.

Streamlit re-reads the page file (app/dashboard.py) on every run, but a module it has imported
stays in memory: it reloads one only when a browser tab is open as the file changes, and only
for files in the page's own folder. So a server started before a change to saber.metrics kept
the old module, and the new page called functions it didn't have (TypeErrors such as
"unexpected keyword argument 'group_by'"). The page calls forget_changed_modules before its
imports on every run, so the saber modules it uses always match each other and the page.
"""

from __future__ import annotations

import sys
from pathlib import Path

PACKAGE = "saber"
PACKAGE_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = PACKAGE_DIR.parents[1]
# Files the code reads at run time, so a change to them counts as a code change too: the
# metric SQL and the glossary. (Not saber.config's paths: importing it here would load a saber
# module early.)
WATCHED = ((REPO_DIR / "sql" / "metrics", "*.sql"), (REPO_DIR / "context", "glossary.md"))
STAMP = "_saber_code_version"  # set on each loaded module: the code version when it was loaded


def code_version(folder: Path = PACKAGE_DIR, watched: tuple[tuple[Path, str], ...] = ()) -> float:
    """The newest modified time of the Python files in folder (the saber package), and of the
    files matching each watched (folder, pattern)."""
    paths = [*folder.rglob("*.py")]
    for watched_folder, pattern in watched:
        paths += watched_folder.glob(pattern)
    return max((path.stat().st_mtime for path in paths), default=0.0)


def _loaded_modules(package: str) -> dict[str, object]:
    return {
        name: module
        for name, module in list(sys.modules.items())
        if name == package or name.startswith(f"{package}.")
    }


def forget_changed_modules(
    package: str = PACKAGE,
    folder: Path = PACKAGE_DIR,
    watched: tuple[tuple[Path, str], ...] = WATCHED,
) -> float:
    """Drop every loaded module of package if any of its files changed since one was loaded.

    The next import then reads the files again. All of them go, not only the changed one,
    because a module that stays keeps its references to the old ones. Call it before importing
    the package, and pass what it returns to stamp_modules after.
    """
    version = code_version(folder, watched)
    loaded = _loaded_modules(package)
    if any(getattr(module, STAMP, version) < version for module in loaded.values()):
        for name in loaded:
            del sys.modules[name]
    return version


def stamp_modules(version: float, package: str = PACKAGE) -> None:
    """Mark the package's newly loaded modules with the code version read before they loaded."""
    for module in _loaded_modules(package).values():
        if not hasattr(module, STAMP):
            setattr(module, STAMP, version)
