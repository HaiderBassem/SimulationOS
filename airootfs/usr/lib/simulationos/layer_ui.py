"""Shared start-up for SimulationOS's GTK layers over the desktop
(simos-overview, simos-search): call prepare() before importing Gtk.

    prepare()            gtk4-layer-shell preloaded, software rendering
    release(window)      once the window exists: apps started from here get
                         the user's environment, not those two settings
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


# Carries the user's own LD_PRELOAD and GSK_RENDERER across the restart.
SAVED = "_SIMOS_LAYER_UI_ENV"
_user_env = {}


def prepare():
    global _user_env
    saved = os.environ.pop(SAVED, None)
    if saved is None:
        user = {k: os.environ.get(k) for k in ("LD_PRELOAD", "GSK_RENDERER")}
        # GTK's GPU renderer wakes the graphics card first (1.2 s on a hybrid
        # laptop); drawing these small layers in software takes milliseconds.
        os.environ.setdefault("GSK_RENDERER", "cairo")
        # gtk4-layer-shell must load before libwayland-client: restart with it preloaded.
        if os.path.exists(LAYER_LIB) and LAYER_LIB not in os.environ.get("LD_PRELOAD", ""):
            os.environ["LD_PRELOAD"] = (LAYER_LIB + " " + os.environ.get("LD_PRELOAD", "")).strip()
            os.environ[SAVED] = json.dumps(user)
            os.execv(sys.executable, [sys.executable] + sys.argv)
        saved = json.dumps(user)
    _user_env = json.loads(saved)
    # The library is loaded; the dynamic loader reads LD_PRELOAD only when a
    # program starts. Apps launched from here must not get it: a GTK 3 app
    # (Firefox) given GTK 4 crashes before its first window.
    _set("LD_PRELOAD", without_layer_lib(_user_env.get("LD_PRELOAD")))


def without_layer_lib(preload):
    """LD_PRELOAD with gtk4-layer-shell taken out; None when nothing is left."""
    rest = [p for p in (preload or "").replace(":", " ").split() if p != LAYER_LIB]
    return " ".join(rest) or None


def release(window):
    """GTK reads GSK_RENDERER once, when the first window is realized; after
    that, give apps launched from here the user's value back."""
    def restore(*_):
        _set("GSK_RENDERER", _user_env.get("GSK_RENDERER"))
    if window.get_realized():
        restore()
    else:
        window.connect_after("realize", restore)


def _set(name, value):
    if value is None:
        os.environ.pop(name, None)
    else:
        os.environ[name] = value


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
