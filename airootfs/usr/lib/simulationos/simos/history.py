"""What changed? Events the system already records, newest first.

Sources, all read-only:
- packages: /var/log/pacman.log, one event per transaction;
- SimulationOS updates: the backups apply-to-system.sh keeps of the files it
  replaced (/var/backups/simulationos/STAMP for the system,
  ~/.local/state/simulationos/backup-STAMP for your configuration);
- services: system and user units that are in the failed state now, with
  the time they failed (systemd's StateChangeTimestamp).

Nothing new is recorded or monitored. What is NOT tracked is said plainly
(NOT_TRACKED), so an empty history is not read as "nothing changed".
"""
import os
import re
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Callable, List, Optional

PACMAN_LOG = "/var/log/pacman.log"
SYSTEM_BACKUPS = "/var/backups/simulationos"

NOT_TRACKED = ("Not tracked: files you edit by hand, programs installed without pacman "
               "(Flatpak, AppImage, pip, npm), and changes made in Settings.")


@dataclass
class Event:
    time: float                    # Unix time
    source: str                    # packages | simulationos | services
    title: str                     # one plain sentence
    details: List[str] = field(default_factory=list)
    undo: str = ""                 # how to undo it, in words ("" = not possible / not needed)
    undo_command: List[str] = field(default_factory=list)   # argv, if one command does it
    complete: bool = True          # False: a package transaction that did not finish

    def to_dict(self):
        return asdict(self)


# ── packages ────────────────────────────────────────────────────────────────
STAMP = re.compile(r"^\[([0-9T:+ -]+)\] \[(ALPM|PACMAN)\] (.*)$")
ACTION = re.compile(r"^(installed|upgraded|downgraded|reinstalled|removed) (\S+) \((.*)\)$")


def _when(stamp: str) -> Optional[float]:
    """pacman's timestamps: 2026-12-05T23:58:47+0300, or 2019-01-01 12:00 (old)."""
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M"):
        try:
            d = datetime.strptime(stamp, fmt)
            return d.timestamp() if d.tzinfo else d.replace(tzinfo=None).timestamp()
        except ValueError:
            continue
    return None


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def _package_event(when, command, actions, complete):
    counts = {}
    for verb, _, _ in actions:
        counts[verb] = counts.get(verb, 0) + 1
    words = {"upgraded": "updated", "downgraded": "downgraded", "installed": "installed",
             "reinstalled": "reinstalled", "removed": "removed"}
    parts = [f"{words[v]} {_plural(counts[v], 'package')}" for v in
             ("upgraded", "downgraded", "installed", "removed", "reinstalled") if v in counts]
    title = (parts[0][0].upper() + parts[0][1:] + (", " + ", ".join(parts[1:]) if parts[1:] else "")) \
        if parts else "Package transaction"
    if not complete:
        title += " (did not finish)"
    details = []
    for verb, name, ver in actions:
        details.append(f"{verb} {name} {ver.replace(' -> ', ' → ')}")
    if command:
        details.append(f"command: pacman {command}")
    undo, undo_cmd = "", []
    if counts.get("upgraded") or counts.get("downgraded"):
        undo = "Put back the previous versions: simos-update undo (from the package cache)"
        undo_cmd = ["simos-update", "undo"]
    elif counts.get("installed") and not counts.get("removed"):
        names = " ".join(n for v, n, _ in actions if v == "installed")
        undo = f"Remove what was installed: sudo pacman -Rns {names}" if len(names) < 200 else \
            "Remove what was installed with pacman -Rns (the list is in the details)"
    elif counts.get("removed"):
        names = " ".join(n for v, n, _ in actions if v == "removed")
        undo = f"Install again: sudo pacman -S {names}" if len(names) < 200 else \
            "Install the removed packages again with pacman -S (the list is in the details)"
    return Event(when, "packages", title, details, undo, undo_cmd, complete)


def package_events(path=PACMAN_LOG, since: float = 0) -> List[Event]:
    """One event per pacman transaction that changed packages."""
    out = []
    try:
        f = open(path, encoding="utf-8", errors="replace")
    except OSError:
        return out
    command, when, actions, open_tx = "", None, [], False
    with f:
        for line in f:
            m = STAMP.match(line.rstrip("\n"))
            if not m:
                continue
            stamp, who, msg = m.groups()
            if who == "PACMAN" and msg.startswith("Running '"):
                command = msg[len("Running 'pacman "):-1] if msg.startswith("Running 'pacman ") else ""
                continue
            if msg == "transaction started":
                if open_tx and actions and when and when >= since:
                    out.append(_package_event(when, command, actions, False))
                when, actions, open_tx = _when(stamp), [], True
                continue
            a = ACTION.match(msg)
            if a and open_tx:
                actions.append(a.groups())
                continue
            if msg in ("transaction completed", "transaction failed", "transaction interrupted") and open_tx:
                if actions and when and when >= since:
                    out.append(_package_event(when, command, actions, msg == "transaction completed"))
                open_tx, actions, command = False, [], ""
    if open_tx and actions and when and when >= since:
        out.append(_package_event(when, command, actions, False))
    return out


# ── SimulationOS's own backups ──────────────────────────────────────────────
BACKUP_STAMP = re.compile(r"^(?:backup-)?(\d{8}-\d{6})$")


def _stamp_time(name):
    m = BACKUP_STAMP.match(name)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y%m%d-%H%M%S").timestamp()
    except ValueError:
        return None


def _count_files(d, limit=5000):
    n = 0
    for _, _, files in os.walk(d):
        n += len(files)
        if n >= limit:
            break
    return n


def backup_events(system_dir=SYSTEM_BACKUPS, user_dir=None, since: float = 0) -> List[Event]:
    user_dir = user_dir or os.path.join(os.environ.get("XDG_STATE_HOME") or
                                        os.path.expanduser("~/.local/state"), "simulationos")
    out = []
    latest = ""
    try:
        with open(os.path.join(system_dir, "latest")) as f:
            latest = os.path.basename(f.read().strip())
    except OSError:
        pass
    for base, who in ((system_dir, "system"), (user_dir, "user")):
        try:
            names = os.listdir(base)
        except OSError:
            continue
        for name in names:
            t = _stamp_time(name)
            path = os.path.join(base, name)
            if t is None or t < since or not os.path.isdir(path):
                continue
            n = _count_files(path)
            top = sorted(os.listdir(path))[:8]
            if who == "system":
                title = "SimulationOS system files updated"
                undo = ("Restore the files it replaced: sudo ./scripts/apply-to-system.sh --rollback "
                        "(in the SimulationOS checkout)" if name == latest else
                        f"The files it replaced are kept in {path}")
            else:
                title = "Your desktop configuration updated by SimulationOS"
                undo = f"The files it replaced are kept in {path.replace(os.path.expanduser('~'), '~', 1)}"
            out.append(Event(t, "simulationos", title,
                             [f"{_plural(n, 'file')} backed up first: {', '.join(top)}"
                              + (", …" if len(os.listdir(path)) > 8 else "")], undo))
    return out


# ── services ────────────────────────────────────────────────────────────────
def unit_events(run: Callable = subprocess.run, since: float = 0) -> List[Event]:
    """Units failed right now, with when they failed."""
    out = []
    for scope in ([], ["--user"]):
        try:
            r = run(["systemctl", *scope, "list-units", "--state=failed", "--plain", "--no-legend",
                     "--no-pager"], capture_output=True, text=True, timeout=5)
            names = [line.split()[0] for line in (r.stdout or "").splitlines() if line.strip()]
            if not names:
                continue
            r = run(["systemctl", *scope, "show", "--timestamp=unix", "-p", "Id,StateChangeTimestamp,Result",
                     "--", *names], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            continue
        for block in (r.stdout or "").strip().split("\n\n"):
            props = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
            stamp = props.get("StateChangeTimestamp", "")
            t = float(stamp[1:]) if stamp.startswith("@") and stamp[1:].replace(".", "").isdigit() else None
            if not props.get("Id") or t is None or t < since:
                continue
            who = "your" if scope else "a system"
            out.append(Event(t, "services", f"{props['Id']} ({who} service) failed",
                             [f"result: {props.get('Result', '?')}",
                              f"log: journalctl {' '.join(scope)} -b -u {props['Id']}".replace("  ", " ")],
                             "Restart it from the Command Center (Ctrl+Shift+Esc) once the cause is fixed"))
    return out


def events(days: float = 30, now: Optional[float] = None, pacman_log=PACMAN_LOG, system_dir=SYSTEM_BACKUPS,
           user_dir=None, run: Callable = subprocess.run) -> List[Event]:
    """Everything since `days` ago, newest first."""
    now = now if now is not None else datetime.now(timezone.utc).timestamp()
    since = now - days * 86400
    found = package_events(pacman_log, since) + backup_events(system_dir, user_dir, since) + unit_events(run, since)
    return sorted(found, key=lambda e: e.time, reverse=True)
