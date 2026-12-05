"""Scenarios: a whole setup for a kind of work, applied and left in one step.

/etc/xdg/simulationos/scenarios.conf ships Backend, Frontend, Writing and
System administration; a section in ~/.config/simulationos/scenarios.conf
replaces one. A scenario names its windows (workspace:app), a focus profile
and a desktop mode. Applying builds a workspace layout from it and restores
that (simos.workspaces: only installed apps, open windows left alone), then
starts the focus profile and sets the mode. What it changed is recorded, so
leaving puts back exactly that; apps are never closed.
"""
import configparser
import json
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from simos import focus, workspaces

SYSTEM = os.environ.get("SIMOS_SCENARIOS", "/etc/xdg/simulationos/scenarios.conf")
NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
PACKAGE = re.compile(r"^[a-z0-9@_+][a-z0-9@._+-]{0,79}$")      # never starts with - or . (pacman package names)
WINDOW = re.compile(r"^(\d{1,2}):([A-Za-z0-9][A-Za-z0-9._-]{0,120})$")
MODES = ("cosy", "focus", "game", "glass", "keep")


def user_file():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                        "simulationos", "scenarios.conf")


def state_file():
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "simulationos", "scenario.json")


@dataclass
class Scenario:
    id: str
    name: str
    about: str = ""
    windows: List[Tuple[int, str]] = field(default_factory=list)    # (workspace, app .desktop id)
    install: List[str] = field(default_factory=list)
    focus: str = ""
    mode: str = "keep"

    def layout(self) -> dict:
        """The windows as a workspace layout (simos.workspaces format)."""
        return {"version": workspaces.VERSION, "workspaces": [],
                "windows": [{"app": app, "workspace": ws} for ws, app in self.windows]}


def _scenario(sid, sec, profiles) -> Tuple[Scenario, List[str]]:
    problems = []
    s = Scenario(sid, sec.get("name", sid.capitalize()).strip()[:60], sec.get("about", "").strip()[:200])
    for item in sec.get("windows", "").split():
        m = WINDOW.match(item)
        if not m or not 1 <= int(m.group(1)) <= 10:
            problems.append(f"[{sid}] windows: {item!r} is not WORKSPACE:APP (workspace 1 to 10)")
            continue
        app = m.group(2) if m.group(2).endswith(".desktop") else m.group(2) + ".desktop"
        s.windows.append((int(m.group(1)), app))
    for pkg in sec.get("install", "").split():
        if PACKAGE.match(pkg):
            s.install.append(pkg)
        else:
            problems.append(f"[{sid}] install: {pkg!r} is not a package name")
    s.focus = sec.get("focus", "").strip()
    if s.focus and s.focus not in profiles:
        problems.append(f"[{sid}] focus: no profile {s.focus!r} (simos focus lists them)")
        s.focus = ""
    s.mode = sec.get("mode", "keep").strip()
    if s.mode not in MODES:
        problems.append(f"[{sid}] mode: {', '.join(MODES)}")
        s.mode = "keep"
    return s, problems


def load(system=None, user=None, profiles=None) -> Tuple[Dict[str, Scenario], List[str]]:
    profiles = profiles if profiles is not None else focus.load()[0]
    found, problems = {}, []
    for path in (system or SYSTEM, user or user_file()):
        cp = configparser.ConfigParser(interpolation=None, default_section="__none__")
        try:
            with open(path, encoding="utf-8") as f:
                cp.read_file(f)
        except OSError:
            continue
        except configparser.Error as e:
            problems.append(f"{path}: {str(e).splitlines()[0]}")
            continue
        for sid in cp.sections():
            if not NAME.match(sid):
                problems.append(f"{path}: [{sid}] names use a-z, 0-9 and -")
                continue
            s, probs = _scenario(sid, cp[sid], profiles)
            found[sid] = s
            problems += [f"{path}: {p}" for p in probs]
    return found, problems


@dataclass
class Plan:
    scenario: Scenario
    windows: List[workspaces.Step]
    focus: str                       # profile to start, or ""
    mode: str                        # mode to set, or "" (keep, or already in it)
    install: List[str]               # packages offered (only if an app is missing)

    def lines(self) -> List[str]:
        out = workspaces.report(self.windows)
        if self.focus:
            out.append(f"{'focus':<16} {self.focus} (Do Not Disturb and its length; ends by itself)")
        if self.mode:
            out.append(f"{'desktop mode':<16} {self.mode}")
        if self.install:
            out.append(f"{'not installed':<16} install them with: sudo pacman -S --needed {' '.join(self.install)}")
        return out


def plan(s: Scenario, clients, monitors, apps, current_mode="cosy") -> Plan:
    steps = workspaces.plan(s.layout(), clients, monitors, apps)
    missing = any(st.kind == "not-installed" for st in steps)
    mode = s.mode if s.mode != "keep" and s.mode != current_mode else ""
    return Plan(s, steps, s.focus, mode, s.install if missing else [])


def record(s: Scenario, mode_before: str, mode_set: bool, focus_started: bool):
    path = state_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump({"scenario": s.id, "name": s.name, "mode_before": mode_before if mode_set else "",
                   "focus_started": focus_started}, f)


def current():
    try:
        with open(state_file()) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def forget():
    try:
        os.unlink(state_file())
    except OSError:
        pass
