"""SimulationOS Settings - where settings are read, written and applied.

Every setting has a getter and a setter. Most are a KEY in simos.conf (the
same file every simos-* command reads); a few are a command (the theme, the
wallpaper) or another program's file (swaync's popup time). The helpers
below make each of those one call in pages.py.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile

HOME = os.path.expanduser("~")
CONFIG = os.environ.get("XDG_CONFIG_HOME", os.path.join(HOME, ".config"))
SYSTEM_CONF = "/etc/xdg/simulationos/simos.conf"
USER_CONF = os.path.join(CONFIG, "simulationos", "simos.conf")


# ── simos.conf ──────────────────────────────────────────────────────────────
def _read(path):
    values = {}
    try:
        with open(path) as f:
            for line in f:
                m = re.match(r"^([A-Z_][A-Z0-9_]*)=(.*)$", line.rstrip("\n"))
                if m:
                    values[m.group(1)] = m.group(2).strip().strip('"')
    except OSError:
        pass
    return values


def conf_get(key, default=""):
    """A setting: yours if set, else the system default, else `default`."""
    v = _read(USER_CONF).get(key)
    if v is None:
        v = _read(SYSTEM_CONF).get(key)
    return default if v is None or v == "" else v


def conf_set(key, value):
    """Write one setting to your simos.conf, keeping every other line."""
    os.makedirs(os.path.dirname(USER_CONF), exist_ok=True)
    lines = []
    try:
        with open(USER_CONF) as f:
            lines = [l for l in f if not l.startswith(key + "=")]
    except OSError:
        pass
    lines.append(f"{key}={value}\n")
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(USER_CONF), prefix=".simos.conf.")
    with os.fdopen(fd, "w") as f:
        f.writelines(lines)
    os.replace(tmp, USER_CONF)


def conf_is_default(key):
    return key not in _read(USER_CONF)


def conf_reset(key):
    """Forget your value: the system default applies again."""
    try:
        with open(USER_CONF) as f:
            lines = [l for l in f if not l.startswith(key + "=")]
        with open(USER_CONF, "w") as f:
            f.writelines(lines)
    except OSError:
        pass


# ── running things ──────────────────────────────────────────────────────────
class CommandError(RuntimeError):
    pass


def run(*cmd, check=True, timeout=30):
    """Run a command; its error output becomes the message the user sees."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise CommandError(f"{cmd[0]} is not installed")
    except subprocess.TimeoutExpired:
        raise CommandError(f"{cmd[0]} did not answer")
    if check and r.returncode != 0:
        raise CommandError((r.stderr or r.stdout).strip() or f"{cmd[0]} failed")
    return r.stdout.strip()


def output(*cmd, default=""):
    try:
        return run(*cmd)
    except CommandError:
        return default


def spawn(*cmd):
    """Start something that outlives Settings (a terminal, a mixer)."""
    subprocess.Popen(cmd, start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def have(program):
    return shutil.which(program) is not None


def hypr_eval(lua):
    out = run("hyprctl", "eval", lua)
    if out not in ("", "ok"):
        raise CommandError(out)


def apply_desktop():
    """Re-apply the Hyprland options from simos.conf (see hyprland.lua)."""
    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return
    hypr_eval("SimOS.apply_settings()")
    # Focus, game and glass change some of these: put the mode back on top.
    if current_mode() != "cosy":
        run("simos-mode", current_mode())


def current_mode():
    p = os.path.join(os.environ.get("XDG_STATE_HOME", os.path.join(HOME, ".local", "state")),
                     "simulationos", "mode")
    try:
        with open(p) as f:
            return f.read().strip() or "cosy"
    except OSError:
        return "cosy"


def edit_file(path):
    """Open a file in the user's editor, in a terminal."""
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or "nvim"
    spawn("kitty", "--class", "simos-edit", "--title", os.path.basename(path),
          "sh", "-c", f'{editor} "$0"', path)


# ── other programs' files ───────────────────────────────────────────────────
SWAYNC = os.path.join(CONFIG, "swaync", "config.json")


def swaync_get(key, default):
    try:
        with open(SWAYNC) as f:
            return json.load(f).get(key, default)
    except (OSError, ValueError):
        return default


def swaync_set(key, value):
    with open(SWAYNC) as f:
        data = json.load(f)
    data[key] = value
    tmp = SWAYNC + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, SWAYNC)
    run("swaync-client", "-R", check=False)


HYPRSUNSET = os.path.join(CONFIG, "hypr", "hyprsunset.conf")


def sunset_times():
    """(day starts, night starts) from the hyprsunset schedule, as "H:MM"."""
    try:
        with open(HYPRSUNSET) as f:
            text = f.read()
    except OSError:
        return "7:00", "19:30"
    day = re.search(r"time\s*=\s*(\d+:\d\d)\s*\n\s*identity\s*=\s*true", text)
    night = re.search(r"time\s*=\s*(\d+:\d\d)\s*\n\s*temperature", text)
    return (day.group(1) if day else "7:00"), (night.group(1) if night else "19:30")


def sunset_set(day=None, night=None, temperature=None):
    with open(HYPRSUNSET) as f:
        text = f.read()
    if day:
        text = re.sub(r"(time\s*=\s*)\d+:\d\d(\s*\n\s*identity\s*=\s*true)", rf"\g<1>{day}\2", text)
    if night:
        text = re.sub(r"(time\s*=\s*)\d+:\d\d(\s*\n\s*temperature)", rf"\g<1>{night}\2", text)
    if temperature:
        text = re.sub(r"(temperature\s*=\s*)\d+", rf"\g<1>{temperature}", text)
    with open(HYPRSUNSET, "w") as f:
        f.write(text)
    # hyprsunset reads its schedule at start; keep a night light switched by
    # hand (simos-nightlight's flag) as it was.
    flag = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "simulationos", "nightlight")
    try:
        with open(flag) as f:
            manual = f.read().strip()
    except OSError:
        manual = ""
    subprocess.run(["pkill", "-u", str(os.getuid()), "-x", "hyprsunset"])
    if manual in ("on", "off"):
        run("simos-nightlight", manual, check=False)
    else:
        spawn("hyprsunset")


# ── displays ────────────────────────────────────────────────────────────────
MONITORS_LUA = os.path.join(CONFIG, "hypr", "monitors.lua")


def monitors():
    try:
        return json.loads(run("hyprctl", "monitors", "all", "-j"))
    except (CommandError, ValueError):
        return []


def monitor_line(name, mode, scale):
    return ('hl.monitor({ output = %s, mode = %s, position = "auto", scale = %s })'
            % (json.dumps(name), json.dumps(mode), scale))


def monitor_apply(name, mode, scale):
    """Apply now and remember it in monitors.lua (loaded by hyprland.lua)."""
    hypr_eval(monitor_line(name, mode, scale))
    lines = {}
    try:
        with open(MONITORS_LUA) as f:
            for line in f:
                m = re.search(r'output = "([^"]+)"', line)
                if m:
                    lines[m.group(1)] = line.rstrip("\n")
    except OSError:
        pass
    lines[name] = monitor_line(name, mode, scale)
    with open(MONITORS_LUA, "w") as f:
        f.write("-- Displays, written by Settings (Super+S). Edit freely; Settings\n"
                "-- rewrites only the lines of the displays you change there.\n")
        for n in sorted(lines):
            f.write(lines[n] + "\n")


# ── Wi-Fi country (simos.regdom) ─────────────────────────────────────────────
def _text(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ""


def wifi_country_get():
    from simos import regdom
    return regdom.current(_text(regdom.CONF)) or regdom.WORLD


def wifi_country_options():
    """[(code, "Country name (CC)")] for every country wireless-regdb knows."""
    from simos import regdom
    names = {}
    for line in _text("/usr/share/zoneinfo/iso3166.tab").splitlines():
        if line and not line.startswith("#") and "\t" in line:
            cc, name = line.split("\t", 1)
            names[cc] = name.strip()
    codes = regdom.known(_text(regdom.CONF)) - {regdom.WORLD}
    return [(regdom.WORLD, "Not set: world rules, the fewest channels")] + \
        sorted(((cc, f"{names.get(cc, cc)} ({cc})") for cc in codes), key=lambda o: o[1].casefold())


def wifi_country_set(cc):
    from simos import admin
    # Through polkit: the password dialog may stay open a while.
    run(*admin.command("wifi-country", cc), timeout=300)
