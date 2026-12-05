"""Shared start-up for SimulationOS's GTK layers over the desktop
(simos-overview, simos-search): call prepare() before importing Gtk.

    prepare()            gtk4-layer-shell preloaded, software rendering
    toggle("search")     True if one was open (and is now closed): exit then
    palette()            the theme's colours (simos-theme), hex without '#'
    rgba(hex, alpha)     for CSS
"""
import json
import os
import signal
import sys


def _read(path, mode="r"):
    with open(path, mode) as f:
        return f.read()


LAYER_LIB = "/usr/lib/libgtk4-layer-shell.so"
RUNTIME = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "simulationos")
THEME = os.path.join(os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state")),
                     "simulationos", "theme.json")
DEFAULTS = {"base": "0d1626", "surface": "1a2740", "border": "253450", "subtext": "9fb0c9",
            "text": "d7e3f4", "accent": "7fdcff", "accent2": "b4befe", "mint": "a6e3c1",
            "rose": "f38ba8", "peach": "fab387"}


def prepare():
    # GTK's GPU renderer wakes the graphics card first (1.2 s on a hybrid
    # laptop); drawing these small layers in software takes milliseconds.
    os.environ.setdefault("GSK_RENDERER", "cairo")
    # gtk4-layer-shell must load before libwayland-client: restart with it preloaded.
    if os.path.exists(LAYER_LIB) and LAYER_LIB not in os.environ.get("LD_PRELOAD", ""):
        os.environ["LD_PRELOAD"] = (LAYER_LIB + " " + os.environ.get("LD_PRELOAD", "")).strip()
        os.execv(sys.executable, [sys.executable] + sys.argv)


def pidfile(name):
    return os.path.join(RUNTIME, name + ".pid")


def toggle(name):
    """Opening it again closes it (the same key toggles). Returns True when
    one was running and has been asked to close; otherwise records this one."""
    os.makedirs(RUNTIME, exist_ok=True)
    path = pidfile(name)
    try:
        pid = int(_read(path))
        if f"simos-{name}".encode() in _read(f"/proc/{pid}/cmdline", "rb"):
            os.kill(pid, signal.SIGTERM)
            return True
    except (OSError, ValueError):
        pass
    with open(path, "w") as f:
        f.write(str(os.getpid()))
    return False


def forget(name):
    try:
        if int(_read(pidfile(name))) == os.getpid():
            os.unlink(pidfile(name))
    except (OSError, ValueError):
        pass


def palette():
    p = dict(DEFAULTS)
    try:
        p.update({k: v for k, v in json.load(open(THEME))["palette"].items() if isinstance(v, str)})
    except (OSError, ValueError, KeyError, AttributeError):
        pass
    return {k: v.lstrip("#") for k, v in p.items()}


def rgba(hexcolour, alpha):
    h = hexcolour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


def on_sigterm(app):
    """Close cleanly on SIGTERM (sent by toggle())."""
    from gi.repository import GLib
    try:
        import gi
        gi.require_version("GLibUnix", "2.0")
        from gi.repository import GLibUnix
        add = GLibUnix.signal_add
    except (ValueError, ImportError):
        add = GLib.unix_signal_add
    add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: (app.quit(), False)[1])
