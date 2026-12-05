"""Installed icon and cursor themes (Settings → Appearance).

A theme is a folder in ~/.local/share/icons, ~/.icons or /usr/share/icons.
Icon themes hold icons (size folders, or a Directories= list in
index.theme); cursor themes have a cursors/ folder. Some do both.
"""
import os

DIRS = [os.path.expanduser("~/.local/share/icons"), os.path.expanduser("~/.icons"), "/usr/share/icons"]
NOT_THEMES = ("default", "hicolor", "locolor")     # fallbacks and aliases, not choices


def icon_themes(dirs=None):
    """Installed themes that hold icons (not only cursors), by folder name."""
    return _themes(dirs, lambda path: any(os.path.isdir(os.path.join(path, d))
                                           for d in ("scalable", "16x16", "symbolic", "48x48", "apps"))
                   or _has_directories(path))


def cursor_themes(dirs=None):
    return _themes(dirs, lambda path: os.path.isdir(os.path.join(path, "cursors")))


def _has_directories(path):
    try:
        with open(os.path.join(path, "index.theme"), encoding="utf-8", errors="replace") as f:
            return any(line.startswith("Directories=") and line.strip() != "Directories=" for line in f)
    except OSError:
        return False


def _themes(dirs, keep):
    dirs = dirs or DIRS
    found = set()
    for d in dirs:
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for n in names:
            path = os.path.join(d, n)
            if n not in NOT_THEMES and os.path.isdir(path) and keep(path):
                found.add(n)
    return sorted(found, key=str.lower)
