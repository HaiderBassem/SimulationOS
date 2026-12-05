"""Focus profiles: named focus sessions in a readable file.

/etc/xdg/simulationos/focus-profiles.conf ships them; a section with the
same name in ~/.config/simulationos/focus-profiles.conf replaces it.
Everything is validated here; simos-focus reads the result as plain
key=value lines and never runs anything from the file as shell.
"""
import configparser
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

SYSTEM = os.environ.get("SIMOS_FOCUS_PROFILES", "/etc/xdg/simulationos/focus-profiles.conf")
MODES = ("cosy", "focus", "game", "glass", "keep")
NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
DESKTOP_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")      # gtk-launch argument; never an option


def user_file():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
                        "simulationos", "focus-profiles.conf")


@dataclass
class Profile:
    id: str
    name: str
    about: str = ""
    minutes: int = 25
    dnd: str = "on"
    mode: str = "keep"
    workspace: int = 0               # 0: stay where you are
    open: List[str] = field(default_factory=list)

    def lines(self) -> str:
        """What simos-focus reads (key=value, one per line, values validated)."""
        return "\n".join([f"id={self.id}", f"minutes={self.minutes}", f"dnd={self.dnd}", f"mode={self.mode}",
                          f"workspace={self.workspace}", "open=" + " ".join(self.open)]) + "\n"


def _profile(pid: str, sec) -> Tuple[Profile, List[str]]:
    problems = []
    p = Profile(pid, sec.get("name", pid.replace("-", " ").capitalize()).strip()[:60], sec.get("about", "").strip()[:200])
    try:
        p.minutes = int(sec.get("minutes", "25"))
        if not 1 <= p.minutes <= 600:
            raise ValueError
    except ValueError:
        problems.append(f"[{pid}] minutes: a whole number from 1 to 600")
        p.minutes = 25
    p.dnd = sec.get("dnd", "on").strip()
    if p.dnd not in ("on", "off", "keep"):
        problems.append(f"[{pid}] dnd: on, off or keep")
        p.dnd = "on"
    p.mode = sec.get("mode", "keep").strip()
    if p.mode not in MODES:
        problems.append(f"[{pid}] mode: {', '.join(MODES)}")
        p.mode = "keep"
    ws = sec.get("workspace", "").strip()
    if ws:
        if ws.isdigit() and 1 <= int(ws) <= 10:
            p.workspace = int(ws)
        else:
            problems.append(f"[{pid}] workspace: 1 to 10, or empty")
    for app in sec.get("open", "").split():
        app = app if app.endswith(".desktop") else app + ".desktop"
        if DESKTOP_ID.match(app):
            p.open.append(app)
        else:
            problems.append(f"[{pid}] open: {app!r} is not an app name")
    return p, problems


def load(system=None, user=None) -> Tuple[Dict[str, Profile], List[str]]:
    """(profiles in file order, problems). A broken setting falls back to its
    default and is reported; a broken file is reported and skipped."""
    profiles, problems = {}, []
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
        for pid in cp.sections():
            if not NAME.match(pid):
                problems.append(f"{path}: [{pid}] names use a-z, 0-9 and -")
                continue
            p, probs = _profile(pid, cp[pid])
            profiles[pid] = p
            problems += [f"{path}: {x}" for x in probs]
    return profiles, problems
