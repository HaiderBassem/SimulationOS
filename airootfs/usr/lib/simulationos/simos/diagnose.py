"""Deterministic health checks: each turns evidence into a finding.

A finding says what was observed, the evidence it rests on, how sure we are,
what to do and what doing it changes, and whether it needs an administrator.
No guessing presented as fact: a cause is only "verified" when the evidence
shows it directly; otherwise it is "likely" or the finding stays an
observation.

Thresholds are named constants below, so they can be read and argued about.
"""
import json
import os
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from typing import List, Optional

from . import admin, config
from .system import Snapshot

# Confidence
OBSERVED = "observed"      # a fact about the machine, no cause claimed
LIKELY = "likely"          # a probable cause, from indirect evidence
VERIFIED = "verified"      # the evidence shows the cause directly

# Severity
INFO, WARNING, PROBLEM = "info", "warning", "problem"

# Thresholds (PSI is the share of time tasks waited, in percent)
MEMORY_SOME_WARN = 10.0    # avg60: apps often wait for memory
MEMORY_FULL_PROBLEM = 5.0  # avg10: everything stalls on memory (thrashing)
CPU_SOME_WARN = 60.0       # avg60: runnable tasks waited most of the time
IO_FULL_WARN = 20.0        # avg60: everything waited for the disk
DISK_FREE_WARN = 0.10      # under 10 % free
DISK_FREE_PROBLEM = 0.03   # under 3 % free, or under 2 GiB
DISK_MIN_BYTES = 2 * 1024 ** 3
BATTERY_HEALTH_WARN = 60   # % of design capacity
HOT_MARGIN = 5.0           # °C below the chip's own "high" mark


@dataclass
class Action:
    label: str                          # "Close Firefox", "Open the disk usage view"
    command: List[str]                  # argv, never a shell string
    changes: str = ""                   # what doing it changes
    needs_admin: bool = False


@dataclass
class Finding:
    id: str                             # stable, for tests and suppressing
    severity: str
    title: str                          # one plain sentence
    detail: str                         # why it matters
    confidence: str
    evidence: List[str] = field(default_factory=list)   # "what we read: value"
    cause: Optional[str] = None
    actions: List[Action] = field(default_factory=list)


def _gib(n):
    return f"{n / 1024 ** 3:.1f} GiB"


def check_memory(s: Snapshot) -> List[Finding]:
    p, m = s.memory.pressure, s.memory
    if not p.available:
        return []
    ev = [f"/proc/pressure/memory: some avg60={p.some60:.1f}% full avg10={p.full10:.1f}%",
          f"available {_gib(m.available)} of {_gib(m.total)}, swap used {_gib(m.swap_used)}"]
    top = max(s.apps, key=lambda a: a.memory, default=None)
    cause, actions = None, []
    endable = top is not None and top.kind == "app"
    if top:
        ev.append(f"largest app: {top.name} (pid {top.pid}) {_gib(top.memory)}")
        cause = f"{top.name} holds the most memory ({_gib(top.memory)})"
        if endable:
            actions.append(Action(f"Close {top.name}", ["simos-center", "--end", str(top.pid)],
                                  f"asks {top.name} to quit; unsaved work in it may be lost"))
    if p.full10 >= MEMORY_FULL_PROBLEM:
        return [Finding("memory-thrashing", PROBLEM, "The computer is out of memory and has slowed down",
                        "Every program is waiting while memory is shuffled to swap.", LIKELY if top else OBSERVED,
                        ev, cause, actions)]
    if p.some60 >= MEMORY_SOME_WARN:
        return [Finding("memory-pressure", WARNING, "Memory is getting tight",
                        "Apps sometimes wait for memory; opening more will slow things down.",
                        LIKELY if top else OBSERVED, ev, cause, actions)]
    return []


def check_cpu(s: Snapshot) -> List[Finding]:
    p = s.cpu.pressure
    if not p.available or p.some60 < CPU_SOME_WARN:
        return []
    top = max(s.apps, key=lambda a: a.percent, default=None)
    ev = [f"/proc/pressure/cpu: some avg60={p.some60:.1f}%", f"CPU busy {s.cpu.percent:.0f}% now",
          f"load average {s.cpu.load[0]:.2f} on {s.cpu.cores} cores"]
    cause = None
    if top and top.percent >= 25:
        ev.append(f"busiest app: {top.name} (pid {top.pid}) {top.percent:.0f}% of all cores")
        cause = f"{top.name} is using {top.percent:.0f}% of the processor"
    return [Finding("cpu-busy", WARNING, "The processor has been overloaded for the last minute",
                    "Programs queue for the processor, so everything responds late.",
                    LIKELY if cause else OBSERVED, ev, cause)]


def check_io(s: Snapshot) -> List[Finding]:
    p = s.io_pressure
    if not p.available or p.full60 < IO_FULL_WARN:
        return []
    return [Finding("io-stall", WARNING, "The disk is slowing everything down",
                    "Programs keep waiting for the disk to read or write.", OBSERVED,
                    [f"/proc/pressure/io: full avg60={p.full60:.1f}%"])]


def check_disks(s: Snapshot) -> List[Finding]:
    out = []
    for d in s.disks:
        if not d.total:
            continue
        frac = d.free / d.total
        ev = [f"{d.mount} ({d.fstype} on {d.device}): {_gib(d.free)} free of {_gib(d.total)}"]
        if frac < DISK_FREE_PROBLEM or d.free < DISK_MIN_BYTES:
            sev, title = PROBLEM, f"{d.mount} is almost full"
        elif frac < DISK_FREE_WARN:
            sev, title = WARNING, f"{d.mount} is getting full"
        else:
            continue
        actions = [Action("See what uses the space", ["kitty", "--hold", "-e", "dust", "-x", d.mount],
                          "only shows sizes; you choose what to delete")]
        if d.mount == "/":
            actions.append(Action("Clear old package downloads", admin.command("clean-package-cache", "1"),
                                  "keeps one previous version of each package (enough for one undo)",
                                  needs_admin=True))
        out.append(Finding(f"disk-full:{d.mount}", sev, title,
                           "When a disk fills up, apps fail to save and updates can break halfway.",
                           OBSERVED, ev, actions=actions))
    return out


def check_temperature(s: Snapshot) -> List[Finding]:
    if not s.temperatures:
        return []
    t = s.temperatures[0]
    mark = t.high or (t.critical - 10 if t.critical else None)
    if not mark or t.celsius < mark - HOT_MARGIN:
        return []
    return [Finding("cpu-hot", WARNING, f"The processor is hot ({t.celsius:.0f} °C)",
                    "Hot processors slow themselves down; sustained heat shortens a laptop's life.", OBSERVED,
                    [f"{t.label}: {t.celsius:.0f} °C (high {t.high or '-'} °C, critical {t.critical or '-'} °C)"])]


def check_battery(s: Snapshot) -> List[Finding]:
    out = []
    for b in s.power.batteries:
        if b.health is not None and b.health < BATTERY_HEALTH_WARN:
            out.append(Finding(f"battery-worn:{b.name}", INFO, f"The battery holds {b.health}% of its original charge",
                               "It runs out sooner than it did when new. This is wear, not a fault.", VERIFIED,
                               [f"{b.name}: full charge now / design = {b.health}%"]))
    return out


def failed_units(run=subprocess.run) -> List[Finding]:
    """Failed systemd units, system and yours."""
    out = []
    if not shutil.which("systemctl"):
        return out
    for scope in ([], ["--user"]):
        try:
            r = run(["systemctl", *scope, "--failed", "--output=json", "--no-pager"],
                    capture_output=True, text=True, timeout=5)
            units = json.loads(r.stdout or "[]")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            continue
        for u in units:
            name = u.get("unit", "?")
            out.append(Finding(f"unit-failed:{name}", WARNING, f"A {'background service of yours' if scope else 'system service'} failed: {name}",
                               u.get("description", ""), VERIFIED,
                               [f"systemctl {' '.join(scope)} --failed: {name} ({u.get('active', '')}/{u.get('sub', '')})".replace("  ", " ")],
                               actions=[Action("Show its log", ["kitty", "--hold", "-e", "journalctl", *scope, "-b", "-u", name,
                                                                "-n", "50", "--no-pager"], "only shows the log"),
                                        Action("Restart it",
                                               ["systemctl", "--user", "restart", name] if scope else
                                               admin.command("restart-unit", name),
                                               "starts the service again", needs_admin=not scope)]))
    return out


CHECKS = (check_memory, check_cpu, check_io, check_disks, check_temperature, check_battery)
ORDER = {PROBLEM: 0, WARNING: 1, INFO: 2}


def check_config(user_path=None, system_path=config.SYSTEM_CONF) -> List[Finding]:
    """Invalid lines in your simos.conf: commands use the default instead,
    so nothing breaks, but the setting you wrote has no effect."""
    _, problems = config.effective(system_path, user_path)
    if not problems:
        return []
    path = problems[0].file
    n = len(problems)
    return [Finding("config-invalid", WARNING,
                    "A setting you changed has no effect" if n == 1 else f"{n} settings you changed have no effect",
                    "They are not valid, so the default is used instead.", VERIFIED,
                    [f"{os.path.basename(p.file)} line {p.line}: {p.key}={p.value} - {p.message}" for p in problems],
                    actions=[Action("Edit the file", ["kitty", "--class", "simos-edit", "-e", "nano", path],
                                    "opens it in a text editor")])]


def check_network(rep) -> List[Finding]:
    """The first broken step of the network chain (simos.network.radar), with
    the fix that matches it."""
    if rep is None or rep.broken is None:
        return []
    step = next((x for x in rep.steps if x.name == rep.broken), None)
    if step is None:                                   # the check itself failed
        return [Finding("network-unchecked", WARNING, rep.summary, "", OBSERVED, [])]
    connected = [d for d in rep.devices if d.state.startswith("connected")]
    actions = []
    if rep.broken == "link":
        if "Wi-Fi is turned off" in step.sentence:
            actions.append(Action("Turn Wi-Fi on", ["nmcli", "radio", "wifi", "on"], "turns the Wi-Fi radio on"))
        actions.append(Action("Choose a network", ["simos-wifi"], "shows the networks in range"))
    elif rep.broken == "address" and connected:
        actions.append(Action("Reconnect", ["nmcli", "device", "connect", connected[0].name],
                              f"asks {connected[0].connection or connected[0].name} for an address again"))
    elif rep.broken == "portal" and rep.portal_url:
        actions.append(Action("Open the sign-in page", ["xdg-open", rep.portal_url],
                              "opens the page the network redirects to"))
    elif rep.broken == "internet":
        actions.append(Action("Check again", ["nmcli", "networking", "connectivity", "check"],
                              "asks NetworkManager to test the connection now"))
    if rep.broken in ("address", "gateway", "dns"):
        actions.append(Action("Network settings", ["nm-connection-editor"], "only opens the settings"))
    detail = {"link": "Nothing else can work until a network is connected.",
              "address": "Without an address the computer cannot talk to the router.",
              "gateway": "The computer has an address but no route to the internet.",
              "dns": "The internet may be reachable, but names like archlinux.org cannot be looked up, "
                     "so websites and updates fail.",
              "internet": "The network itself works, but nothing beyond it is reachable.",
              "portal": "Until you sign in (hotel, airport, café Wi-Fi), the internet is blocked."}[rep.broken]
    confidence = OBSERVED if rep.broken == "internet" else VERIFIED
    return [Finding(f"network-{rep.broken}", PROBLEM, step.sentence, detail, confidence, step.evidence,
                    actions=actions)]


def findings(s: Snapshot, units=True, net=None) -> List[Finding]:
    """net: a simos.network.radar() report, when the caller ran one (it costs
    a ping and a lookup, so it is not done on every refresh)."""
    out = [f for check in CHECKS for f in check(s)] + check_config() + check_network(net)
    if units:
        out += failed_units()
    return sorted(out, key=lambda f: ORDER.get(f.severity, 9))


def verdict(found: List[Finding]):
    """(level, sentence) for the top of the command center."""
    if any(f.severity == PROBLEM for f in found):
        return PROBLEM, next(f.title for f in found if f.severity == PROBLEM)
    if any(f.severity == WARNING for f in found):
        n = sum(f.severity == WARNING for f in found)
        return WARNING, found[0].title if n == 1 else f"{n} things need attention"
    return "ok", "Everything is running smoothly"


def to_dict(f: Finding):
    return asdict(f)
