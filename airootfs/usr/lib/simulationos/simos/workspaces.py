"""Workspaces: save which app is on which workspace and monitor, and restore it.

A layout is a readable JSON file in ~/.config/simulationos/workspaces/:

    {"version": 1, "saved": "2026-12-06 01:10",
     "workspaces": [{"id": 1, "name": "Code", "monitor": "eDP-1"}],
     "windows":    [{"app": "kitty.desktop", "class": "kitty", "workspace": 1,
                     "monitor": "eDP-1", "title": "~/Projects"}]}

Only apps with an installed .desktop file are saved (the file stores its
id, never a command). Restoring:
- starts only apps that are installed, with the Exec line of their own
  .desktop file, through Hyprland's exec rules (`workspace N silent`), so
  the window opens there without taking focus;
- waits for each window, with a timeout, and reports apps that opened no
  window;
- never closes or moves a window you opened yourself: each window already
  open counts for one saved window of that app, and is left where it is;
  only the rest are started (an app that keeps one window per process,
  like Firefox, may open its new window where it wants: that is reported);
- a workspace whose monitor is not connected goes to the current monitor,
  and that is reported;
- names workspaces (Hyprland's rename dispatcher, and a default_name rule
  so the name comes back when the workspace is created again).
"""
import json
import os
import re
import shlex
import subprocess
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

VERSION = 1
LAYOUT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,60}$")
DESKTOP_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}\.desktop$")
WS_NAME = re.compile(r"^[^\"\\\n\r]{1,40}$")      # goes inside a Lua string: no quotes, backslashes, newlines
MONITOR = re.compile(r"^[A-Za-z0-9-]{1,40}$")
FIELD_CODE = re.compile(r"%[fFuUdDnNickvm%]")
WAIT = 15.0                                       # seconds for a window to appear


def folder():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                        "simulationos", "workspaces")


# ── apps ────────────────────────────────────────────────────────────────────
@dataclass
class App:
    id: str
    exec: str
    wm_class: str = ""
    name: str = ""
    terminal: bool = False           # Terminal=true: runs inside kitty (SimulationOS's terminal)


def _read_desktop(path):
    entry, main = {}, False
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line.startswith("["):
                    main = line == "[Desktop Entry]"
                elif main and "=" in line:
                    k, v = line.split("=", 1)
                    entry.setdefault(k.strip(), v.strip())
    except OSError:
        return None
    return entry


def installed_apps(dirs=None) -> Dict[str, App]:
    """Applications with a .desktop file, by id (user files win)."""
    if dirs is None:
        data_home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        dirs = [data_home] + (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    apps = {}
    for d in dirs:
        base = os.path.join(d, "applications")
        for root, _dirs, names in os.walk(base):
            for n in names:
                if not n.endswith(".desktop"):
                    continue
                app_id = os.path.relpath(os.path.join(root, n), base).replace("/", "-")
                if app_id in apps or not DESKTOP_ID.match(app_id):
                    continue
                e = _read_desktop(os.path.join(root, n))
                if not e or e.get("Type") != "Application" or not e.get("Exec") or e.get("Hidden") == "true":
                    continue
                apps[app_id] = App(app_id, e["Exec"], e.get("StartupWMClass", ""), e.get("Name", ""),
                                   e.get("Terminal", "").lower() == "true")
    return apps


def app_for_class(wm_class: str, apps: Dict[str, App]) -> Optional[App]:
    """The installed app a window class belongs to: StartupWMClass, then the
    file name (kitty.desktop, org.gnome.Nautilus.desktop, firefox.desktop)."""
    c = (wm_class or "").lower()
    if not c:
        return None
    for a in apps.values():
        if a.wm_class and a.wm_class.lower() == c:
            return a
    for a in apps.values():
        stem = a.id[:-len(".desktop")].lower()
        if stem == c or stem.endswith("." + c):
            return a
    return None


def command(app: App) -> str:
    """The app's Exec line without field codes (%u, %F...), as one shell
    string for Hyprland; it comes from the installed .desktop file."""
    parts = [p for p in shlex.split(app.exec) if not FIELD_CODE.fullmatch(p)]
    cmd = " ".join(shlex.quote(FIELD_CODE.sub("", p)) for p in parts if FIELD_CODE.sub("", p))
    return f"kitty -e {cmd}" if app.terminal else cmd


# ── save ────────────────────────────────────────────────────────────────────
def hypr(what, run=subprocess.run):
    try:
        r = run(["hyprctl", what, "-j"], capture_output=True, text=True, timeout=3)
        return json.loads(r.stdout or "null")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def snapshot(clients, monitors, workspaces, apps, names=None) -> dict:
    """The current arrangement as a layout (normal workspaces only)."""
    mon_name = {m.get("id"): m.get("name", "") for m in monitors or []}
    names = names or {}
    windows, skipped = [], []
    for c in sorted(clients or [], key=lambda c: (c.get("workspace", {}).get("id", 0), c.get("at", [0, 0]))):
        ws = c.get("workspace", {}).get("id", 0)
        if ws <= 0 or not c.get("mapped", True) or c.get("hidden"):
            continue
        app = app_for_class(c.get("class") or c.get("initialClass"), apps)
        if not app:
            skipped.append(c.get("class") or "?")
            continue
        windows.append({"app": app.id, "class": c.get("class", ""), "workspace": ws,
                        "monitor": mon_name.get(c.get("monitor"), ""), "title": (c.get("title") or "")[:80]})
    used = {w["workspace"] for w in windows}
    wss = []
    for w in sorted(workspaces or [], key=lambda w: w.get("id", 0)):
        if w.get("id", 0) > 0 and (w["id"] in used or names.get(w["id"])):
            name = names.get(w["id"]) or (w.get("name") if w.get("name") != str(w["id"]) else "")
            wss.append({"id": w["id"], "name": name or "", "monitor": w.get("monitor", "")})
    return {"version": VERSION, "saved": time.strftime("%Y-%m-%d %H:%M"), "workspaces": wss,
            "windows": windows, "not_saved": sorted(set(skipped))}


def path_for(name):
    if not LAYOUT_NAME.match(name or ""):
        raise ValueError("layout names use letters, digits, space, _ . -")
    return os.path.join(folder(), name + ".json")


def save(name, layout):
    path = path_for(name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(layout, f, indent=1)
        f.write("\n")
    os.replace(tmp, path)
    return path


def load(name) -> dict:
    with open(path_for(name)) as f:
        layout = json.load(f)
    if layout.get("version") != VERSION:
        raise ValueError(f"layout version {layout.get('version')!r} is not {VERSION}")
    return layout


def layouts() -> List[str]:
    try:
        return sorted(n[:-5] for n in os.listdir(folder()) if n.endswith(".json") and LAYOUT_NAME.match(n[:-5]))
    except OSError:
        return []


# ── restore ─────────────────────────────────────────────────────────────────
@dataclass
class Step:
    kind: str        # launch | already-open | not-installed | name | monitor-missing | invalid
    app: str = ""
    workspace: int = 0
    detail: str = ""
    lua: List[str] = field(default_factory=list)      # what is sent to Hyprland
    result: str = ""                                    # after running: placed | no-window | sent


def plan(layout, clients, monitors, apps) -> List[Step]:
    """What restoring would do, without doing it."""
    steps = []
    connected = {m.get("name") for m in monitors or []}
    focused = next((m.get("name") for m in monitors or [] if m.get("focused")), None) or \
        next(iter(sorted(connected)), "")
    open_count = {}                      # windows already open, per app
    for c in clients or []:
        if c.get("workspace", {}).get("id", 0) > 0:
            a = app_for_class(c.get("class"), apps)
            if a:
                open_count[a.id] = open_count.get(a.id, 0) + 1
    several = len(connected) > 1         # monitor rules only matter with more than one
    for w in layout.get("workspaces", []):
        ws, name, mon = w.get("id"), w.get("name") or "", w.get("monitor") or ""
        if not isinstance(ws, int) or not 1 <= ws <= 99:
            steps.append(Step("invalid", workspace=0, detail=f"workspace {ws!r}"))
            continue
        lua = []
        if mon and MONITOR.match(mon) and mon not in connected:
            steps.append(Step("monitor-missing", workspace=ws, detail=f"{mon} is not connected; using {focused}"))
            mon = focused
        if several and mon and MONITOR.match(mon):
            lua.append(f'hl.workspace_rule({{ workspace = "{ws}", monitor = "{mon}" }})')
        if name:
            if not WS_NAME.match(name):
                steps.append(Step("invalid", workspace=ws, detail=f"workspace name {name!r}"))
            else:
                lua.append(f'hl.workspace_rule({{ workspace = "{ws}", default_name = "{name}" }})')
                lua.append(f'hl.dispatch(hl.dsp.workspace.rename({{ workspace = {ws}, name = "{name}" }}))')
        if lua:
            steps.append(Step("name", workspace=ws, detail=name or mon, lua=lua))
    for w in layout.get("windows", []):
        app_id, ws = w.get("app", ""), w.get("workspace")
        if not DESKTOP_ID.match(app_id or "") or not isinstance(ws, int) or not 1 <= ws <= 99:
            steps.append(Step("invalid", app=str(app_id)[:60], detail="not an app id or workspace"))
            continue
        if open_count.get(app_id, 0) > 0:  # one of your windows counts for one saved window
            open_count[app_id] -= 1
            steps.append(Step("already-open", app_id, ws, "left where it is"))
            continue
        app = apps.get(app_id)
        if not app:
            steps.append(Step("not-installed", app_id, ws))
            continue
        cmd = command(app)
        lua = f'hl.exec_cmd({json.dumps(cmd)}, {{ workspace = "{ws} silent" }})'
        steps.append(Step("launch", app_id, ws, app.name or app_id, [lua]))
    return steps


def run_plan(steps, run=subprocess.run, clients=None, sleep=time.sleep, wait=WAIT, now=time.monotonic):
    """Send each step to Hyprland; for launches, wait until a window of that
    app appears (or the timeout), then report where it went."""
    clients = clients or (lambda: hypr("clients", run) or [])
    for s in steps:
        # Windows that exist before this app is started, so a fast window is
        # not mistaken for one that was already there.
        before = {c.get("address") for c in clients()} if s.kind == "launch" else set()
        for lua in s.lua:
            try:
                run(["hyprctl", "eval", lua], capture_output=True, text=True, timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                s.result = "failed"
        if s.kind != "launch" or s.result == "failed":
            if s.lua and not s.result:
                s.result = "sent"
            continue
        deadline = now() + wait
        s.result = "no-window"
        while now() < deadline:
            new = [c for c in clients() if c.get("address") not in before]
            if new:
                ws = new[0].get("workspace", {}).get("id")
                s.result = "placed" if ws == s.workspace else f"opened on workspace {ws}"
                break
            sleep(0.25)
    return steps


def report(steps) -> List[str]:
    words = {"launch": "start", "already-open": "already open", "not-installed": "not installed",
             "monitor-missing": "monitor missing", "invalid": "skipped", "name": "workspace"}
    out = []
    for s in steps:
        if s.kind == "launch" and s.result:
            words["launch"] = "started"
        what = s.app or f"workspace {s.workspace}"
        res = {"placed": f"on workspace {s.workspace}", "no-window": f"opened no window in {WAIT:g} s",
               "sent": "", "failed": "Hyprland did not answer"}.get(s.result, s.result)
        out.append(f"{words.get(s.kind, s.kind):<16} {what}" + (f"  {s.detail}" if s.detail else "")
                   + (f"  ({res})" if res else ""))
    return out
